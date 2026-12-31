
"""HTTP contract tests for the KODE task queue API."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from catch.web import queue_api
from catch.web.app import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Ensure every test starts and ends with an unconfigured queue."""
    queue_api.shutdown_queue()
    with TestClient(app) as test_client:
        yield test_client
    queue_api.shutdown_queue()


def test_unconfigured_queue_is_explicit(client: TestClient) -> None:
    response = client.get("/api/queue/status")
    assert response.status_code == 200
    assert response.json() == {
        "available": False,
        "execution_enabled": False,
        "tasks": 0,
    }

    assert client.get("/api/queue/tasks").status_code == 503
    assert client.post(
        "/api/queue/tasks",
        json={"prompt": "Analyze this project"},
    ).status_code == 503


def test_submit_and_retrieve_completed_task(client: TestClient) -> None:
    queue_api.configure_queue(lambda prompt, cancel: f"result:{prompt}")

    response = client.post(
        "/api/queue/tasks",
        json={"prompt": "Inspect tests"},
    )
    assert response.status_code == 202

    task = response.json()
    task_id = task["id"]
    assert task["status"] in {"queued", "running", "completed"}

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        current = client.get(f"/api/queue/tasks/{task_id}")
        assert current.status_code == 200
        if current.json()["status"] == "completed":
            break
        time.sleep(0.01)

    assert current.json()["status"] == "completed"
    assert current.json()["result"] == "result:Inspect tests"

    listed = client.get("/api/queue/tasks")
    assert listed.status_code == 200
    assert any(item["id"] == task_id for item in listed.json()["tasks"])

    status = client.get("/api/queue/status")
    assert status.json()["execution_enabled"] is True


def test_validation_and_unknown_task(client: TestClient) -> None:
    queue_api.configure_queue(lambda prompt, cancel: prompt)

    for prompt in ("", "x" * 20_001):
        response = client.post(
            "/api/queue/tasks",
            json={"prompt": prompt},
        )
        assert response.status_code == 422

    assert client.get("/api/queue/tasks/missing").status_code == 404
    assert (
        client.post("/api/queue/tasks/missing/cancel").status_code
        == 404
    )


def test_cancel_queued_task(client: TestClient) -> None:
    started = threading.Event()
    release = threading.Event()
    executed: list[str] = []

    def runner(prompt: str, cancel: threading.Event) -> str:
        executed.append(prompt)
        started.set()
        release.wait(3)
        return prompt

    queue_api.configure_queue(runner)

    try:
        first = client.post(
            "/api/queue/tasks",
            json={"prompt": "first"},
        ).json()
        assert started.wait(3)

        second = client.post(
            "/api/queue/tasks",
            json={"prompt": "second"},
        ).json()

        response = client.post(
            f"/api/queue/tasks/{second['id']}/cancel"
        )
        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"

        assert (
            client.post(
                f"/api/queue/tasks/{second['id']}/cancel"
            ).status_code
            == 409
        )

        release.set()

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            current = client.get(f"/api/queue/tasks/{first['id']}")
            if current.json()["status"] == "completed":
                break
            time.sleep(0.01)

        assert current.json()["status"] == "completed"
        assert executed == ["first"]
    finally:
        release.set()


def test_running_task_cancellation(client: TestClient) -> None:
    started = threading.Event()

    def runner(prompt: str, cancel: threading.Event) -> str:
        started.set()
        assert cancel.wait(3)
        return "discard this result"

    queue_api.configure_queue(runner)

    task = client.post(
        "/api/queue/tasks",
        json={"prompt": "cancel running task"},
    ).json()
    assert started.wait(3)

    response = client.post(
        f"/api/queue/tasks/{task['id']}/cancel"
    )
    assert response.status_code == 200

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        current = client.get(f"/api/queue/tasks/{task['id']}")
        if current.json()["status"] == "cancelled":
            break
        time.sleep(0.01)

    assert current.json()["status"] == "cancelled"
    assert current.json()["result"] is None


def test_configure_queue_twice_is_rejected(client: TestClient) -> None:
    queue_api.configure_queue(lambda prompt, cancel: prompt)

    with pytest.raises(RuntimeError):
        queue_api.configure_queue(lambda prompt, cancel: prompt)


def test_shutdown_disables_submissions(client: TestClient) -> None:
    queue_api.configure_queue(lambda prompt, cancel: prompt)
    queue_api.shutdown_queue()

    assert client.get("/api/queue/status").json()["available"] is False
    assert client.post(
        "/api/queue/tasks",
        json={"prompt": "new task"},
    ).status_code == 503
