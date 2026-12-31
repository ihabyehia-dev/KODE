
"""Bounded, cancellable local Ollama execution for KODE Queue."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import Any

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MAX_OUTPUT_CHARS = 100_000
MAX_STREAM_BYTES = 2_000_000


class OllamaQueueError(RuntimeError):
    """A local model request failed or returned unusable data."""


def run_ollama_queue_task(prompt: str, cancel: threading.Event) -> str:
    """Execute one queued prompt using the local Ollama API.

    Cancellation is checked before connecting and between streamed chunks.
    No source files are read or modified.
    """
    if cancel.is_set():
        return ""

    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("A non-empty prompt is required.")

    try:
        task = json.loads(prompt)
    except (ValueError, TypeError) as exc:
        raise OllamaQueueError("Invalid queued chat request.") from exc
    if not isinstance(task, dict) or not isinstance(task.get("model"), str):
        raise OllamaQueueError("Invalid queued chat request.")
    messages = task.get("messages")
    if not isinstance(messages, list) or not messages:
        raise OllamaQueueError("Queued chat messages are missing.")

    payload = json.dumps(
        {
            "model": task["model"],
            "stream": True,
            "think": "low" if task["model"].startswith("gpt-oss:") else False,
            "messages": messages,
            "options": {
                "temperature": 0.1,
                "num_predict": 3200,
                "num_ctx": 16384,
            },
        },
        ensure_ascii=True,
    ).encode("utf-8")

    request = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    chunks: list[str] = []
    total_bytes = 0
    total_chars = 0
    completed = False

    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            for line in response:
                if cancel.is_set():
                    response.close()
                    return ""

                total_bytes += len(line)
                if total_bytes > MAX_STREAM_BYTES:
                    raise OllamaQueueError("Ollama exceeded the response byte limit.")

                event: Any = json.loads(line)
                if not isinstance(event, dict):
                    raise OllamaQueueError("Invalid Ollama response.")

                if event.get("error"):
                    raise OllamaQueueError("Ollama reported an execution error.")

                message = event.get("message")
                if isinstance(message, dict):
                    text = message.get("content")
                    if isinstance(text, str) and text:
                        total_chars += len(text)
                        if total_chars > MAX_OUTPUT_CHARS:
                            raise OllamaQueueError(
                                "Ollama exceeded the visible output limit."
                            )
                        chunks.append(text)

                if event.get("done") is True:
                    completed = True
                    break

    except (OSError, TimeoutError, urllib.error.URLError) as exc:
        if cancel.is_set():
            return ""
        raise OllamaQueueError("The local Ollama connection failed.") from exc
    except (ValueError, TypeError, KeyError) as exc:
        raise OllamaQueueError("Ollama returned invalid response data.") from exc

    if cancel.is_set():
        return ""

    if not completed:
        raise OllamaQueueError("Ollama ended before completing the response.")

    result = "".join(chunks).strip()
    if not result:
        raise OllamaQueueError("Ollama returned no visible answer.")

    return result
