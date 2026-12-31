
"""HTTP API for KODE's bounded local AI task queue.

The queue runner is injected by the application. Until an actual runner is
configured, submissions are rejected rather than silently simulated.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from catch.intelligence.queue import (
    KodeQueue,
    QueueFullError,
    TaskConflictError,
    TaskNotFoundError,
)

router = APIRouter(prefix="/api/queue", tags=["KODE Queue"])

_runner: Callable[[str, threading.Event], str] | None = None
_queue: KodeQueue | None = None
_lock = threading.RLock()


class QueueTaskRequest(BaseModel):
    """Bounded request for one queued AI task."""

    prompt: str = Field(min_length=1, max_length=20_000)


def configure_queue(
    runner: Callable[[str, threading.Event], str],
) -> None:
    """Install a real task runner; intended for application initialization."""
    global _runner, _queue

    if not callable(runner):
        raise TypeError("runner must be callable")

    with _lock:
        if _queue is not None:
            raise RuntimeError("Queue is already configured")

        _runner = runner
        _queue = KodeQueue(runner)


def shutdown_queue() -> None:
    """Cancel outstanding tasks and release the configured queue."""
    global _runner, _queue

    with _lock:
        queue = _queue
        _queue = None
        _runner = None

    if queue is not None:
        queue.close(wait=False)


def _get_queue() -> KodeQueue:
    with _lock:
        if _queue is None:
            raise HTTPException(
                status_code=503,
                detail="KODE Queue execution is not configured yet.",
            )
        return _queue


@router.get("/status")
def queue_status() -> dict[str, Any]:
    """Report whether a real AI task runner has been configured."""
    with _lock:
        queue = _queue

    if queue is None:
        return {
            "available": False,
            "execution_enabled": False,
            "tasks": 0,
        }

    return {
        "available": True,
        "execution_enabled": True,
        "tasks": len(queue.list_tasks()),
    }


@router.post("/tasks", status_code=202)
def submit_queue_task(request: QueueTaskRequest) -> dict[str, Any]:
    """Submit a task only when execution is genuinely configured."""
    queue = _get_queue()

    try:
        return queue.submit(request.prompt)
    except QueueFullError as exc:
        raise HTTPException(
            status_code=429,
            detail="KODE Queue is full.",
        ) from exc
    except TaskConflictError as exc:
        raise HTTPException(
            status_code=503,
            detail="KODE Queue is shutting down.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/tasks")
def list_queue_tasks() -> dict[str, Any]:
    """List retained task snapshots."""
    queue = _get_queue()
    return {"tasks": queue.list_tasks()}


@router.get("/tasks/{task_id}")
def get_queue_task(task_id: str) -> dict[str, Any]:
    """Retrieve a retained task."""
    queue = _get_queue()

    try:
        return queue.get(task_id)
    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Queue task not found.",
        ) from exc


@router.post("/tasks/{task_id}/cancel")
def cancel_queue_task(task_id: str) -> dict[str, Any]:
    """Cancel a pending task or request cooperative cancellation."""
    queue = _get_queue()

    try:
        return queue.cancel(task_id)
    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Queue task not found.",
        ) from exc
    except TaskConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail="Queue task has already finished.",
        ) from exc
