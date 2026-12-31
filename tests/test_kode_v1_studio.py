"""KODE v1 source editor, explicit approval, and read-only research regressions."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from catch.web import app as api
from catch.web import queue_chat_api as chat


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(api, "WORKSPACE", tmp_path)
    monkeypatch.setattr(api, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(api, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(
        api,
        "analyze_project",
        lambda source: {"files": [], "diagnostics": [], "statistics": {}},
    )
    with TestClient(api.app) as testing:
        yield testing
    api.PROJECTS.clear()
    api.REPORTS.clear()
    api.JOBS.clear()


def _project(
    client: TestClient, content: str = "def hello():\n    return 'hi'\n"
) -> str:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipfile_out:
        zipfile_out.writestr("src/main.py", content)
    response = client.post(
        "/api/analyze",
        files={"file": ("source.zip", archive.getvalue(), "application/zip")},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["project_id"])


def _base(project_id: str) -> str:
    return f"/api/workspace/projects/{project_id}"


def test_preview_requires_explicit_approval_and_preserves_source(
    client: TestClient,
) -> None:
    project = _project(client)
    base = _base(project)
    original = client.get(base + "/files/src/main.py")
    assert original.status_code == 200
    original_hash = original.json()["sha256"]
    assert (
        original_hash == hashlib.sha256(original.json()["content"].encode()).hexdigest()
    )
    proposal = client.post(
        base + "/changes/preview",
        json={
            "path": "src/main.py",
            "content": "print('safe')\n",
            "expected_sha256": original_hash,
        },
    )
    assert proposal.status_code == 200, proposal.text
    preview_id = proposal.json()["preview_id"]
    assert "-def hello()" in proposal.json()["diff"]
    assert client.get(base + "/files/src/main.py").json()["sha256"] == original_hash
    assert (
        client.post(
            base + f"/changes/{preview_id}/apply", json={"approve": False}
        ).status_code
        == 400
    )
    applied = client.post(base + f"/changes/{preview_id}/apply", json={"approve": True})
    assert applied.status_code == 200, applied.text
    assert applied.json()["applied"] is True
    assert (
        client.get(base + "/files/src/main.py").json()["content"] == "print('safe')\n"
    )
    assert (
        client.post(
            base + f"/changes/{preview_id}/apply", json={"approve": True}
        ).status_code
        == 404
    )


def test_create_new_file_only_after_approval(client: TestClient) -> None:
    project = _project(client)
    base = _base(project)
    proposal = client.post(
        base + "/changes/preview", json={"path": "docs/notes.md", "content": "local\n"}
    )
    assert proposal.status_code == 200
    assert client.get(base + "/files/docs/notes.md").status_code == 404
    approved = client.post(
        base + f"/changes/{proposal.json()['preview_id']}/apply", json={"approve": True}
    )
    assert approved.status_code == 200, approved.text
    assert client.get(base + "/files/docs/notes.md").json()["content"] == "local\n"


def test_wrong_hash_and_stale_project_rejected(client: TestClient) -> None:
    project = _project(client)
    base = _base(project)
    before = client.get(base + "/files/src/main.py").json()
    bad = client.post(
        base + "/changes/preview",
        json={"path": "src/main.py", "content": "bad", "expected_sha256": "0" * 64},
    )
    assert bad.status_code == 409
    good = client.post(
        base + "/changes/preview",
        json={
            "path": "src/main.py",
            "content": "print(1)\n",
            "expected_sha256": before["sha256"],
        },
    )
    assert good.status_code == 200
    source = api.PROJECTS_DIR / project / "source" / "src" / "main.py"
    source.write_text("changed elsewhere\n", encoding="utf-8")
    refused = client.post(
        base + f"/changes/{good.json()['preview_id']}/apply", json={"approve": True}
    )
    assert refused.status_code == 409
    assert source.read_text(encoding="utf-8") == "changed elsewhere\n"


@pytest.mark.parametrize(
    "path",
    [
        "../escape.py",
        "./src/main.py",
        "src//main.py",
        "C:/secret",
        "src/../main.py",
        "src/back\\slash.py",
    ],
)
def test_unsafe_paths_are_rejected(client: TestClient, path: str) -> None:
    project = _project(client)
    response = client.post(
        _base(project) + "/changes/preview", json={"path": path, "content": "x"}
    )
    assert response.status_code in (400, 409)


def test_symlink_escape_is_rejected(client: TestClient, tmp_path: Path) -> None:
    project = _project(client)
    source = api.PROJECTS_DIR / project / "source"
    outside = tmp_path / "outside.py"
    outside.write_text("SECRET", encoding="utf-8")
    try:
        (source / "link.py").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks unavailable")
    read = client.get(_base(project) + "/files/link.py")
    assert read.status_code == 409
    assert "SECRET" not in read.text
    assert (
        client.post(
            f"/api/research/projects/{project}/search", json={"query": "SECRET"}
        ).status_code
        == 409
    )


def test_research_search_is_read_only_and_cited(client: TestClient) -> None:
    project = _project(client, "def cancellation_handler():\n    return 'cancelled'\n")
    url = f"/api/research/projects/{project}/search"
    result = client.post(url, json={"query": "cancellation_handler"})
    assert result.status_code == 200, result.text
    hit = result.json()["results"][0]
    assert hit["path"] == "src/main.py"
    assert hit["matches"][0]["line"] == 1
    assert "cancellation_handler" in hit["matches"][0]["text"]
    assert (
        "def cancellation_handler()"
        in client.get(_base(project) + "/files/src/main.py").json()["content"]
    )


def test_research_uses_existing_queue_and_hides_prompts(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(client, "def cancel_task():\n    return True\n")
    import catch.web.research_api as research

    async def status() -> dict[str, Any]:
        return {"ollama_running": True, "models": ["demo-model"]}

    class FakeQueue:
        prompt: str = ""

        def submit(self, value: str) -> dict[str, Any]:
            self.prompt = value
            return {"id": "a" * 32, "status": "queued", "prompt": value}

    fake = FakeQueue()
    monkeypatch.setattr(api, "ai_chat_status", status)
    monkeypatch.setattr(chat, "_queue_instance", lambda: fake)
    response = client.post(
        f"/api/research/projects/{project}/tasks",
        json={"question": "cancel_task", "model": "demo-model"},
    )
    assert response.status_code == 202, response.text
    assert response.json()["task"]["id"] == "a" * 32
    assert "prompt" not in response.json()["task"]
    messages = json.loads(fake.prompt)["messages"]
    assert "src/main.py" in messages[-1]["content"]
    assert "L1" in messages[-1]["content"]
    assert research.MAX_EVIDENCE_CHARS < 20_000


def test_ai_suggestion_does_not_apply_without_preview(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(client, "def main():\n    return 1\n")
    before = client.get(_base(project) + "/files/src/main.py").json()

    async def status() -> dict[str, Any]:
        return {"ollama_running": True, "models": ["demo-model"]}

    class FakeQueue:
        prompt: str = ""

        def submit(self, prompt: str) -> dict[str, Any]:
            self.prompt = prompt
            return {"id": "f" * 32, "status": "queued", "prompt": prompt}

    fake = FakeQueue()
    monkeypatch.setattr(api, "ai_chat_status", status)
    monkeypatch.setattr(chat, "_queue_instance", lambda: fake)
    response = client.post(
        _base(project) + "/suggest",
        json={
            "path": "src/main.py",
            "instruction": "Change return value to 2",
            "model": "demo-model",
        },
    )
    assert response.status_code == 202, response.text
    assert response.json()["source_sha256"] == before["sha256"]
    assert "prompt" not in response.json()["task"]
    assert "def main()" in json.loads(fake.prompt)["messages"][-1]["content"]
    assert client.get(_base(project) + "/files/src/main.py").json() == before


def test_research_excludes_sensitive_environment_files(client: TestClient) -> None:
    project = _project(client, "safe = 'public'\n")
    root = api.PROJECTS_DIR / project / "source"
    (root / ".env.production").write_text(
        "SECRET_TOKEN=NEVER_LEAK_ME\n", encoding="utf-8"
    )
    (root / "private.key").write_text("NEVER_LEAK_ME", encoding="utf-8")
    response = client.post(
        f"/api/research/projects/{project}/search", json={"query": "NEVER_LEAK_ME"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["results"] == []
    assert "NEVER_LEAK_ME" not in response.text


def test_binary_content_is_not_opened_as_text(client: TestClient) -> None:
    project = _project(client)
    (api.PROJECTS_DIR / project / "source" / "blob.bin").write_bytes(b"\x00\x01\x02")
    response = client.get(_base(project) + "/files/blob.bin")
    assert response.status_code == 415


def test_large_unreviewable_diff_rejected(client: TestClient) -> None:
    project = _project(client)
    response = client.post(
        _base(project) + "/changes/preview",
        json={"path": "logs.txt", "content": "different line\n" * 6000},
    )
    assert response.status_code == 413
    assert client.get(_base(project) + "/files/logs.txt").status_code == 404
