
"""Deterministic tests for the KODE AI task queue."""

from __future__ import annotations

import threading
import time

import pytest

from catch.intelligence.queue import (
    KodeQueue,
    QueueFullError,
    TaskConflictError,
    TaskNotFoundError,
)


def test_fifo_order_and_single_worker() -> None:
    started = threading.Event()
    release = threading.Event()
    order: list[str] = []

    def runner(prompt: str, cancel: threading.Event) -> str:
        order.append(prompt)
        if prompt == "first":
            started.set()
            assert release.wait(3)
        return f"result:{prompt}"

    queue = KodeQueue(runner)
    try:
        first = queue.submit("first")
        assert started.wait(3)

        second = queue.submit("second")
        third = queue.submit("third")

        assert queue.get(second["id"])["status"] == "queued"
        assert queue.get(third["id"])["status"] == "queued"

        release.set()

        assert queue.wait(first["id"], 3)["status"] == "completed"
        assert queue.wait(second["id"], 3)["result"] == "result:second"
        assert queue.wait(third["id"], 3)["result"] == "result:third"
        assert order == ["first", "second", "third"]
    finally:
        release.set()
        queue.close(wait=True)


def test_cancel_queued_task() -> None:
    started = threading.Event()
    release = threading.Event()
    executed: list[str] = []

    def runner(prompt: str, cancel: threading.Event) -> str:
        executed.append(prompt)
        started.set()
        assert release.wait(3)
        return prompt

    queue = KodeQueue(runner)
    try:
        first = queue.submit("first")
        assert started.wait(3)

        second = queue.submit("second")
        cancelled = queue.cancel(second["id"])

        assert cancelled["status"] == "cancelled"
        assert cancelled["finished_at"] is not None

        release.set()
        assert queue.wait(first["id"], 3)["status"] == "completed"
        assert executed == ["first"]
    finally:
        release.set()
        queue.close(wait=True)


def test_running_task_cooperative_cancellation() -> None:
    started = threading.Event()

    def runner(prompt: str, cancel: threading.Event) -> str:
        started.set()
        assert cancel.wait(3)
        return "should not be retained"

    queue = KodeQueue(runner)
    try:
        task = queue.submit("cancel me")
        assert started.wait(3)

        snapshot = queue.cancel(task["id"])
        assert snapshot["status"] == "running"

        finished = queue.wait(task["id"], 3)
        assert finished["status"] == "cancelled"
        assert finished["result"] is None
    finally:
        queue.close(wait=True)


def test_capacity_counts_outstanding_tasks() -> None:
    started = threading.Event()
    release = threading.Event()

    def runner(prompt: str, cancel: threading.Event) -> str:
        started.set()
        assert release.wait(3)
        return prompt

    queue = KodeQueue(runner, capacity=2)
    try:
        first = queue.submit("first")
        assert started.wait(3)
        second = queue.submit("second")

        with pytest.raises(QueueFullError):
            queue.submit("third")

        assert queue.cancel(second["id"])["status"] == "cancelled"
        third = queue.submit("third")

        release.set()
        assert queue.wait(first["id"], 3)["status"] == "completed"
        assert queue.wait(third["id"], 3)["status"] == "completed"
    finally:
        release.set()
        queue.close(wait=True)


def test_runner_failure_is_isolated() -> None:
    def runner(prompt: str, cancel: threading.Event) -> str:
        if prompt == "fail":
            raise RuntimeError("sensitive internal error")
        return "success"

    queue = KodeQueue(runner)
    try:
        failed = queue.submit("fail")
        succeeded = queue.submit("succeed")

        result = queue.wait(failed["id"], 3)
        assert result["status"] == "failed"
        assert result["error"] == "Task execution failed."
        assert "sensitive" not in str(result)

        assert queue.wait(succeeded["id"], 3)["result"] == "success"
    finally:
        queue.close(wait=True)


def test_validation_and_missing_tasks() -> None:
    with pytest.raises(ValueError):
        KodeQueue(lambda prompt, cancel: prompt, capacity=0)

    queue = KodeQueue(lambda prompt, cancel: prompt)
    try:
        with pytest.raises(ValueError):
            queue.submit(" ")
        with pytest.raises(ValueError):
            queue.submit("x" * 20_001)
        with pytest.raises(TaskNotFoundError):
            queue.get("missing")
        with pytest.raises(TaskNotFoundError):
            queue.cancel("missing")
        with pytest.raises(TaskNotFoundError):
            queue.wait("missing", 0)
        with pytest.raises(ValueError):
            queue.wait("missing", -1)
    finally:
        queue.close(wait=True)


def test_close_cancels_pending_and_rejects_submissions() -> None:
    started = threading.Event()
    release = threading.Event()

    def runner(prompt: str, cancel: threading.Event) -> str:
        started.set()
        release.wait(3)
        return prompt

    queue = KodeQueue(runner)
    try:
        active = queue.submit("active")
        assert started.wait(3)
        pending = queue.submit("pending")

        queue.close()

        assert queue.get(pending["id"])["status"] == "cancelled"
        with pytest.raises(TaskConflictError):
            queue.submit("new")

        release.set()
        assert queue.wait(active["id"], 3)["status"] == "cancelled"
    finally:
        release.set()
        queue.close(wait=True)


def test_snapshots_are_independent() -> None:
    queue = KodeQueue(lambda prompt, cancel: prompt)
    try:
        task = queue.submit("hello")
        task["prompt"] = "modified"

        snapshot = queue.get(task["id"])
        assert snapshot["prompt"] == "hello"

        listed = queue.list_tasks()
        assert len(listed) == 1
        listed[0]["prompt"] = "modified again"

        assert queue.get(task["id"])["prompt"] == "hello"
    finally:
        queue.close(wait=True)


def test_completed_task_cannot_be_cancelled() -> None:
    queue = KodeQueue(lambda prompt, cancel: "done")
    try:
        task = queue.submit("complete")
        assert queue.wait(task["id"], 3)["status"] == "completed"

        with pytest.raises(TaskConflictError):
            queue.cancel(task["id"])
    finally:
        queue.close(wait=True)


def test_concurrent_submissions_have_unique_ids() -> None:
    ids: list[str] = []
    ids_lock = threading.Lock()

    def submit_many(queue: KodeQueue) -> None:
        for _ in range(10):
            task = queue.submit("concurrent task")
            with ids_lock:
                ids.append(task["id"])

    queue = KodeQueue(lambda prompt, cancel: "done", capacity=100)
    try:
        threads = [
            threading.Thread(target=submit_many, args=(queue,))
            for _ in range(5)
        ]

        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=3)
            assert not thread.is_alive()

        assert len(ids) == 50
        assert len(set(ids)) == 50

        for task_id in ids:
            assert queue.wait(task_id, 5)["status"] == "completed"
    finally:
        queue.close(wait=True)


def test_wait_timeout_returns_current_state() -> None:
    started = threading.Event()
    release = threading.Event()

    def runner(prompt: str, cancel: threading.Event) -> str:
        started.set()
        release.wait(3)
        return prompt

    queue = KodeQueue(runner)
    try:
        task = queue.submit("slow")
        assert started.wait(3)

        before = time.monotonic()
        snapshot = queue.wait(task["id"], timeout=0.02)
        elapsed = time.monotonic() - before

        assert snapshot["status"] == "running"
        assert elapsed < 1

        release.set()
        assert queue.wait(task["id"], 3)["status"] == "completed"
    finally:
        release.set()
        queue.close(wait=True)


def test_history_retains_only_newest_completed_tasks() -> None:
    queue = KodeQueue(lambda prompt, cancel: prompt, history_limit=2)
    try:
        ids = []
        for prompt in ("first", "second", "third", "fourth"):
            task = queue.submit(prompt)
            assert queue.wait(task["id"], 3)["status"] == "completed"
            ids.append(task["id"])
        assert {task["id"] for task in queue.list_tasks()} == set(ids[-2:])
        for task_id in ids[:2]:
            with pytest.raises(TaskNotFoundError):
                queue.get(task_id)
    finally:
        queue.close(wait=True)


def test_history_retention_preserves_outstanding_tasks() -> None:
    started = threading.Event()
    release = threading.Event()
    def runner(prompt: str, cancel: threading.Event) -> str:
        if prompt == "blocked":
            started.set()
            assert release.wait(3)
        return prompt
    queue = KodeQueue(runner, history_limit=0)
    try:
        active = queue.submit("blocked")
        assert started.wait(3)
        pending = queue.submit("pending")
        assert queue.get(active["id"])["status"] == "running"
        assert queue.get(pending["id"])["status"] == "queued"
        release.set()
        deadline = time.monotonic() + 3
        while queue.list_tasks() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert queue.list_tasks() == []
    finally:
        release.set()
        queue.close(wait=True)


def test_invalid_history_limit() -> None:
    with pytest.raises(ValueError):
        KodeQueue(lambda prompt, cancel: prompt, history_limit=-1)
    with pytest.raises(ValueError):
        KodeQueue(lambda prompt, cancel: prompt, history_limit=True)
