"""Regression tests for KODE's local Ollama download manager."""

from __future__ import annotations

import io
import json
import threading
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient

from catch.intelligence.model_downloads import ModelDownloadManager
from catch.web import app as server


class FakeResponse(io.BytesIO):
    """Simulate Ollama's newline-delimited JSON progress stream."""

    def __init__(self, events: list[dict[str, object]]) -> None:
        content = b"".join(
            json.dumps(event).encode("utf-8") + b"\n" for event in events
        )
        super().__init__(content)

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def wait_until_finished(manager: ModelDownloadManager) -> dict[str, object]:
    """Wait briefly for the simulated background download to finish."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        state = manager.status()
        if state["status"] in {"completed", "cancelled", "failed"}:
            return state
        time.sleep(0.01)
    pytest.fail("Simulated download did not finish.")


def test_successful_download_tracks_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[dict[str, object]] = []

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        assert timeout == 30
        assert request.full_url == "http://127.0.0.1:11434/api/pull"
        assert request.get_method() == "POST"
        requests.append(json.loads(request.data or b"{}"))
        return FakeResponse(
            [
                {"status": "downloading", "total": 100, "completed": 25},
                {"status": "downloading", "total": 100, "completed": 80},
                {"status": "success"},
            ]
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    manager = ModelDownloadManager()

    manager.start("qwen2.5-coder:7b")
    result = wait_until_finished(manager)

    assert result["status"] == "completed"
    assert result["percentage"] == 100.0
    assert result["model"] == "qwen2.5-coder:7b"
    assert requests == [{"name": "qwen2.5-coder:7b", "stream": True}]


@pytest.mark.parametrize(
    "model",
    [
        "gpt-oss-agent:20b",
        "llama3.2",
        "qwen2.5-coder:999b",
        "http://example.com/model",
        "",
    ],
)
def test_unsupported_models_are_rejected(model: str) -> None:
    manager = ModelDownloadManager()

    with pytest.raises(ValueError, match="Unsupported model"):
        manager.start(model)

    assert manager.status()["status"] == "idle"


def test_download_failure_can_be_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        nonlocal attempts
        attempts += 1

        if attempts == 1:
            raise OSError("Simulated connection failure")

        return FakeResponse([{"status": "success"}])

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    manager = ModelDownloadManager()

    manager.start("gpt-oss:20b")
    first = wait_until_finished(manager)

    assert first["status"] == "failed"
    assert "Simulated connection failure" in str(first["error"])

    manager.start("gpt-oss:20b")
    second = wait_until_finished(manager)

    assert second["status"] == "completed"
    assert attempts == 2


def test_concurrent_downloads_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered = threading.Event()
    release = threading.Event()

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        entered.set()
        release.wait(timeout=2)
        return FakeResponse([{"status": "success"}])

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    manager = ModelDownloadManager()

    try:
        manager.start("qwen2.5-coder:7b")
        assert entered.wait(timeout=2)

        with pytest.raises(RuntimeError, match="already active"):
            manager.start("gpt-oss:20b")
    finally:
        release.set()

    assert wait_until_finished(manager)["status"] == "completed"


def test_cancellation_stops_download(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered = threading.Event()
    release = threading.Event()

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        entered.set()
        release.wait(timeout=2)
        return FakeResponse(
            [
                {"status": "downloading", "total": 100, "completed": 50},
                {"status": "success"},
            ]
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    manager = ModelDownloadManager()

    try:
        manager.start("qwen2.5-coder:7b")
        assert entered.wait(timeout=2)

        cancelled = manager.cancel()
        assert cancelled["status"] == "cancelling"
    finally:
        release.set()

    result = wait_until_finished(manager)
    assert result["status"] == "cancelled"


def test_api_rejects_unsupported_model_without_starting_download() -> None:
    with TestClient(server.app) as client:
        result = client.post(
            "/api/ai/models/install",
            json={"model": "gpt-oss-agent:20b"},
        )

    assert result.status_code == 400
    assert "Unsupported model" in result.json()["detail"]


def test_api_download_status_returns_snapshot() -> None:
    with TestClient(server.app) as client:
        result = client.get("/api/ai/models/download")

    assert result.status_code == 200
    assert "status" in result.json()
    assert "percentage" in result.json()
    assert "model" in result.json()


def test_api_cancel_without_active_download_returns_conflict() -> None:
    with TestClient(server.app) as client:
        result = client.post("/api/ai/models/cancel")

    assert result.status_code == 409
