"""Ollama runner tests using local fake streams only."""

from __future__ import annotations

import io
import json
import threading
import urllib.request

import pytest

from catch.intelligence.queue_ollama import OllamaQueueError, run_ollama_queue_task


def _prompt(model: str = "qwen3-coder:30b") -> str:
    return json.dumps(
        {"model": model, "messages": [{"role": "user", "content": "hello"}]}
    )


def test_selected_model_and_visible_content(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, object]] = []

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> io.BytesIO:
        seen.append(json.loads(request.data or b"{}"))
        return io.BytesIO(b'{"message":{"content":"Hello"}}\n{"done":true}\n')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert run_ollama_queue_task(_prompt(), threading.Event()) == "Hello"
    assert seen[0]["model"] == "qwen3-coder:30b"
    assert seen[0]["think"] is False


def test_pre_cancel_does_not_contact_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("Ollama should not be contacted")

    monkeypatch.setattr(urllib.request, "urlopen", unexpected)
    cancelled = threading.Event()
    cancelled.set()
    assert run_ollama_queue_task(_prompt(), cancelled) == ""


def test_incomplete_stream_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *args, **kwargs: io.BytesIO(b'{"message":{"content":"partial"}}\n'),
    )
    with pytest.raises(OllamaQueueError, match="before completing"):
        run_ollama_queue_task(_prompt(), threading.Event())
