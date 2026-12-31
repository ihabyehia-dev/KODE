"""Local-only Ollama model download management for KODE."""

from __future__ import annotations

import contextlib
import json
import threading
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any

from catch.intelligence.recommendations import _MODELS

OLLAMA_PULL_URL = "http://127.0.0.1:11434/api/pull"
SUPPORTED_MODELS = frozenset(model.name for model in _MODELS)
MAX_EVENT_BYTES = 64 * 1024


@dataclass
class DownloadState:
    model: str = ""
    status: str = "idle"
    message: str = ""
    completed: int = 0
    total: int = 0
    percentage: float = 0.0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ModelDownloadManager:
    """Manage one explicit, local Ollama model download at a time."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state = DownloadState()
        self._cancel = threading.Event()
        self._worker: threading.Thread | None = None
        self._response: Any = None
        self._generation = 0

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._state.to_dict()

    def start(self, model: str) -> dict[str, Any]:
        if model not in SUPPORTED_MODELS:
            raise ValueError("Unsupported model. Choose a model from KODE Model Hub.")

        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                raise RuntimeError("Another model download is already active.")

            self._generation += 1
            generation = self._generation
            self._cancel = threading.Event()
            self._response = None
            self._state = DownloadState(
                model=model,
                status="downloading",
                message="Connecting to local Ollama...",
            )

            worker = threading.Thread(
                target=self._run,
                args=(model, generation, self._cancel),
                name="kode-model-download",
                daemon=True,
            )
            self._worker = worker
            worker.start()
            return self._state.to_dict()

    def cancel(self) -> dict[str, Any]:
        with self._lock:
            if self._state.status not in ("downloading", "cancelling"):
                raise RuntimeError("No active download to cancel.")

            self._cancel.set()
            self._state.status = "cancelling"
            self._state.message = "Stopping download..."
            response = self._response

        if response is not None:
            with contextlib.suppress(OSError):
                response.close()

        return self.status()

    def _update(self, generation: int, **changes: Any) -> None:
        with self._lock:
            if generation != self._generation:
                return
            for key, value in changes.items():
                setattr(self._state, key, value)

    def _run(
        self,
        model: str,
        generation: int,
        cancel: threading.Event,
    ) -> None:
        completed_successfully = False

        try:
            payload = json.dumps({"name": model, "stream": True}).encode("utf-8")

            request = urllib.request.Request(
                OLLAMA_PULL_URL,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            if cancel.is_set():
                return

            with urllib.request.urlopen(request, timeout=30) as response:
                with self._lock:
                    if generation == self._generation:
                        self._response = response

                for line in response:
                    if cancel.is_set():
                        break

                    if len(line) > MAX_EVENT_BYTES:
                        raise ValueError("Ollama progress event is too large.")

                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise ValueError("Invalid Ollama progress response.")

                    if isinstance(event.get("error"), str):
                        raise RuntimeError(event["error"][:500])

                    status = event.get("status", "")
                    message = str(status)[:200]

                    total = event.get("total", 0)
                    completed = event.get("completed", 0)

                    if not isinstance(total, int) or total < 0:
                        total = 0
                    if not isinstance(completed, int) or completed < 0:
                        completed = 0

                    percentage = (
                        min(100.0, completed * 100.0 / total) if total > 0 else 0.0
                    )

                    self._update(
                        generation,
                        message=message,
                        total=total,
                        completed=completed,
                        percentage=round(percentage, 1),
                    )

                    if status == "success":
                        completed_successfully = True
                        break

            if cancel.is_set():
                self._update(
                    generation,
                    status="cancelled",
                    message="Download cancelled. Retry to resume cached layers.",
                )
            elif completed_successfully:
                self._update(
                    generation,
                    status="completed",
                    message="Model installed successfully.",
                    percentage=100.0,
                )
            else:
                self._update(
                    generation,
                    status="failed",
                    message="Ollama ended the download unexpectedly.",
                    error="Download did not complete.",
                )

        except (
            OSError,
            TimeoutError,
            ValueError,
            TypeError,
            RuntimeError,
            urllib.error.HTTPError,
            urllib.error.URLError,
        ) as exc:
            if cancel.is_set():
                self._update(
                    generation,
                    status="cancelled",
                    message="Download cancelled. Retry to resume cached layers.",
                )
            else:
                self._update(
                    generation,
                    status="failed",
                    message="Model download failed.",
                    error=str(exc)[:500],
                )

        finally:
            with self._lock:
                if generation == self._generation:
                    self._response = None
                    if cancel.is_set() and self._state.status == "cancelling":
                        self._state.status = "cancelled"
                        self._state.message = "Download cancelled."


download_manager = ModelDownloadManager()
