
"""Bounded, sequential, in-memory queue for local AI tasks.

Tasks execute through an injected callable. This module does not execute shell
commands, read repositories, invoke models, or modify source files.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from typing import Any

MAX_QUEUE_TASKS = 50
MAX_HISTORY_TASKS = 100
MAX_RESULT_CHARS = 100_000
MAX_PROMPT_CHARS = 20_000

TaskRunner = Callable[[str, threading.Event], Any]
TERMINAL_STATES = frozenset({"completed", "failed", "cancelled"})


class QueueError(Exception):
    """Base error for queue operations."""


class QueueFullError(QueueError):
    """The queue has reached its configured capacity."""


class TaskNotFoundError(QueueError):
    """The requested task does not exist."""


class TaskConflictError(QueueError):
    """The requested operation conflicts with the task state."""


class KodeQueue:
    """Thread-safe FIFO queue with one worker and cooperative cancellation."""

    def __init__(
        self,
        runner: TaskRunner,
        *,
        capacity: int = MAX_QUEUE_TASKS,
        history_limit: int = MAX_HISTORY_TASKS,
    ) -> None:
        if not callable(runner):
            raise TypeError("runner must be callable")

        if (
            not isinstance(capacity, int)
            or isinstance(capacity, bool)
            or capacity < 1
        ):
            raise ValueError("capacity must be a positive integer")

        if (
            not isinstance(history_limit, int)
            or isinstance(history_limit, bool)
            or history_limit < 0
        ):
            raise ValueError("history_limit must be a non-negative integer")

        self._runner = runner
        self._capacity = capacity
        self._history_limit = history_limit

        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)

        self._pending: deque[str] = deque()
        self._tasks: dict[str, dict[str, Any]] = {}
        self._cancellations: dict[str, threading.Event] = {}

        # Active waiters protect their task records from history pruning.
        self._waiters: dict[str, int] = {}

        # Terminal IDs are ordered by completion, not wall-clock timestamps.
        self._finished: deque[str] = deque()

        self._active: str | None = None
        self._closed = False

        self._worker = threading.Thread(
            target=self._work,
            name="kode-ai-queue",
            daemon=True,
        )
        self._worker.start()

    def submit(self, prompt: str) -> dict[str, Any]:
        """Enqueue a bounded prompt and return its initial snapshot."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")

        if len(prompt) > MAX_PROMPT_CHARS:
            raise ValueError(
                f"prompt exceeds {MAX_PROMPT_CHARS:,} characters"
            )

        with self._condition:
            if self._closed:
                raise TaskConflictError("queue is closed")

            outstanding = sum(
                task["status"] not in TERMINAL_STATES
                for task in self._tasks.values()
            )

            if outstanding >= self._capacity:
                raise QueueFullError("queue capacity reached")

            self._prune_history_locked()

            task_id = uuid.uuid4().hex

            task = {
                "id": task_id,
                "prompt": prompt,
                "status": "queued",
                "created_at": time.time(),
                "started_at": None,
                "finished_at": None,
                "result": None,
                "error": None,
            }

            self._tasks[task_id] = task
            self._pending.append(task_id)

            self._condition.notify_all()
            return copy.deepcopy(task)

    def get(self, task_id: str) -> dict[str, Any]:
        """Return an independent snapshot of one retained task."""
        with self._lock:
            task = self._tasks.get(task_id)

            if task is None:
                raise TaskNotFoundError(task_id)

            return copy.deepcopy(task)

    def list_tasks(self) -> list[dict[str, Any]]:
        """Return retained tasks, newest submissions first."""
        with self._lock:
            return [
                copy.deepcopy(task)
                for task in reversed(list(self._tasks.values()))
            ]

    def cancel(self, task_id: str) -> dict[str, Any]:
        """Cancel pending work or request cooperative running cancellation."""
        with self._condition:
            task = self._tasks.get(task_id)

            if task is None:
                raise TaskNotFoundError(task_id)

            if task["status"] in TERMINAL_STATES:
                raise TaskConflictError("task has already finished")

            if task["status"] == "queued":
                self._pending.remove(task_id)
                task["status"] = "cancelled"
                task["finished_at"] = time.time()
                self._finished.append(task_id)
            else:
                self._cancellations[task_id].set()

            snapshot = copy.deepcopy(task)

            self._condition.notify_all()
            self._prune_history_locked()

            return snapshot

    def wait(
        self,
        task_id: str,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Wait for terminal state, protecting the record while waiting."""
        if timeout is not None and timeout < 0:
            raise ValueError("timeout cannot be negative")

        with self._condition:
            if task_id not in self._tasks:
                raise TaskNotFoundError(task_id)

            self._waiters[task_id] = self._waiters.get(task_id, 0) + 1

            try:
                self._condition.wait_for(
                    lambda: (
                        self._tasks[task_id]["status"] in TERMINAL_STATES
                    ),
                    timeout=timeout,
                )

                return copy.deepcopy(self._tasks[task_id])

            finally:
                remaining = self._waiters[task_id] - 1

                if remaining:
                    self._waiters[task_id] = remaining
                else:
                    del self._waiters[task_id]

                self._prune_history_locked()
                self._condition.notify_all()

    def close(self, *, wait: bool = False) -> None:
        """Stop accepting tasks and request cancellation of outstanding work."""
        with self._condition:
            if not self._closed:
                self._closed = True

                for task_id in list(self._pending):
                    task = self._tasks[task_id]
                    task["status"] = "cancelled"
                    task["finished_at"] = time.time()
                    self._finished.append(task_id)

                self._pending.clear()

                for cancellation in self._cancellations.values():
                    cancellation.set()

                self._condition.notify_all()
                self._prune_history_locked()

        if wait and threading.current_thread() is not self._worker:
            self._worker.join()

    def _prune_history_locked(self) -> None:
        """Prune oldest unprotected terminal tasks.

        Active and queued tasks are never pruned. Tasks with registered
        waiters remain available until those waiters retrieve snapshots.
        """
        while len(self._finished) > self._history_limit:
            removable: str | None = None

            for task_id in self._finished:
                if self._waiters.get(task_id, 0) == 0:
                    removable = task_id
                    break

            if removable is None:
                # All excess terminal records are temporarily protected.
                return

            self._finished.remove(removable)
            self._tasks.pop(removable, None)

    def _work(self) -> None:
        """Process tasks sequentially on the dedicated worker thread."""
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: bool(self._pending) or self._closed
                )

                if self._closed:
                    return

                task_id = self._pending.popleft()
                task = self._tasks[task_id]
                cancellation = threading.Event()

                self._cancellations[task_id] = cancellation
                self._active = task_id

                task["status"] = "running"
                task["started_at"] = time.time()

                prompt = task["prompt"]
                self._condition.notify_all()

            try:
                result = self._runner(prompt, cancellation)

                if not isinstance(result, str):
                    raise TypeError("task runner must return a string")

                if len(result) > MAX_RESULT_CHARS:
                    raise ValueError("task result exceeds size limit")

                error = None

            except Exception:
                result = None
                error = "Task execution failed."

            with self._condition:
                task["finished_at"] = time.time()

                if cancellation.is_set():
                    task["status"] = "cancelled"

                elif error is not None:
                    task["status"] = "failed"
                    task["error"] = error

                else:
                    task["status"] = "completed"
                    task["result"] = result

                self._cancellations.pop(task_id, None)
                self._active = None
                self._finished.append(task_id)

                self._condition.notify_all()
                self._prune_history_locked()
