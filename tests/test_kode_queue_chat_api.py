"""Queue-backed chat contract tests; Ollama is never contacted."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from catch.web import app as server
from catch.web import queue_chat_api


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    queue_chat_api.shutdown_chat_queue()

    async def status() -> dict[str, object]:
        return {"ollama_running": True, "models": ["gpt-oss:20b", "qwen3-coder:30b"]}

    monkeypatch.setattr(server, "ai_chat_status", status)
    with TestClient(server.app) as test_client:
        yield test_client
    queue_chat_api.shutdown_chat_queue()


def _until_terminal(client: TestClient, task_id: str) -> dict[str, object]:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        response = client.get(f"/api/ai/queue/tasks/{task_id}")
        assert response.status_code == 200
        task = response.json()
        if task["status"] in ("completed", "failed", "cancelled"):
            return task
        time.sleep(0.01)
    raise AssertionError("Task did not complete")


def test_selected_model_and_history_reach_runner(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, object]] = []

    def runner(prompt: str, cancel: threading.Event) -> str:
        seen.append(json.loads(prompt))
        return "Real simulated answer"

    monkeypatch.setattr(queue_chat_api, "run_ollama_queue_task", runner)
    response = client.post(
        "/api/ai/queue/tasks",
        json={
            "model": "qwen3-coder:30b",
            "message": "Next question",
            "history": [{"role": "user", "content": "Previous question"}],
        },
    )
    assert response.status_code == 202, response.text
    task_id = response.json()["id"]
    assert "prompt" not in response.json()
    task = _until_terminal(client, task_id)
    assert task["status"] == "completed"
    assert task["result"] == "Real simulated answer"
    assert "prompt" not in task
    assert seen[0]["model"] == "qwen3-coder:30b"
    assert seen[0]["messages"][-2:] == [
        {"role": "user", "content": "Previous question"},
        {"role": "user", "content": "Next question"},
    ]


def test_running_cancellation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = threading.Event()

    def runner(prompt: str, cancel: threading.Event) -> str:
        started.set()
        cancel.wait(2)
        return "must not be shown"

    monkeypatch.setattr(queue_chat_api, "run_ollama_queue_task", runner)
    response = client.post("/api/ai/queue/tasks", json={"message": "Stop"})
    assert response.status_code == 202
    task_id = response.json()["id"]
    assert started.wait(2)
    assert client.post(f"/api/ai/queue/tasks/{task_id}/cancel").status_code == 200
    task = _until_terminal(client, task_id)
    assert task["status"] == "cancelled"
    assert task["result"] is None


def test_validation_and_unknown_task(client: TestClient) -> None:
    assert client.post("/api/ai/queue/tasks", json={"message": ""}).status_code == 422
    assert (
        client.post(
            "/api/ai/queue/tasks", json={"message": "x", "model": "missing"}
        ).status_code
        == 400
    )
    assert client.get("/api/ai/queue/tasks/unknown").status_code == 404
    assert client.post("/api/ai/queue/tasks/unknown/cancel").status_code == 404
