"""Regression tests for the unified chat's automatic (non-editing) verification."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from catch.web import chat_verification as chat
from catch.web import queue_chat_api as queue


def test_identifies_single_existing_file(tmp_path: Path):
    (tmp_path / "scheduler.py").write_text("pass\n")
    nested = tmp_path / "some"
    nested.mkdir()
    (nested / "test_scheduler.py").write_text("pass\n")
    assert (
        chat._candidate_path(tmp_path, "Please repair scheduler.py") == "scheduler.py"
    )
    assert chat._candidate_path(tmp_path, "What is a scheduler?") is None
    assert (
        chat._candidate_path(tmp_path, "Fix scheduler.py and test_scheduler.py") is None
    )


def test_python_syntax_only_without_project(monkeypatch):
    seen = []

    def fake_verify(candidate):
        code = (candidate / "generated_answer.py").read_text()
        check = candidate / "kode_generated_syntax_check/test_kode_syntax.py"
        assert "ast.parse" in check.read_text()
        seen.append(code)
        return {"status": "passed", "counts": {"passed": 1}, "total": 1}

    monkeypatch.setattr(chat.verify, "_verify", fake_verify)
    text = chat.verify_chat_answer(
        "Answer:\n```python\nx = 3\n```",
        question="Write Python",
        project_id=None,
        model="m",
        cancel=threading.Event(),
    )
    assert "Python syntax check passed in Docker" in text
    assert "No project behavior" in text
    assert seen == ["x = 3\n"]


def test_existing_project_tests_and_repair_do_not_modify_source(
    monkeypatch, tmp_path: Path
):
    source = tmp_path / "project"
    source.mkdir()
    (source / "scheduler.py").write_text("def schedule():\n    return 1\n")
    (source / "test_scheduler.py").write_text(
        "from scheduler import schedule\n\ndef test_result():\n    assert schedule() == 2\n"
    )
    original = (source / "scheduler.py").read_bytes()
    from catch.web import app

    monkeypatch.setattr(app, "project_source", lambda _: source)
    monkeypatch.setattr(app, "verify_tree", lambda _: None)
    executed = []

    def fake_verify(candidate):
        code = (candidate / "scheduler.py").read_text()
        executed.append(code)
        return {
            "status": "passed" if "return 2" in code else "failed",
            "counts": {
                "passed": 2 if "return 2" in code else 1,
                "failed": 0 if "return 2" in code else 1,
            },
            "total": 2,
            "failures": [] if "return 2" in code else ["test_result: expected 2"],
        }

    monkeypatch.setattr(chat.verify, "_verify", fake_verify)
    monkeypatch.setattr(
        chat.verify, "_repair", lambda *args: "def schedule():\n    return 2\n"
    )
    phases = []
    result = chat.verify_chat_answer(
        "```python\ndef schedule():\n    return 1\n```",
        question="Fix scheduler.py",
        project_id="abc",
        model="qwen",
        cancel=threading.Event(),
        progress=lambda phase, attempt: phases.append((phase, attempt)),
    )
    assert phases == [("verifying", 1), ("repairing", 1), ("verifying", 2)]
    assert "return 2" in result
    assert "pytest checks passed in Docker" in result
    assert "Repairs: 1" in result
    assert len(executed) == 2
    assert (source / "scheduler.py").read_bytes() == original


def test_unavailable_docker_does_not_claim_pass(monkeypatch):
    monkeypatch.setattr(
        chat.verify,
        "_verify",
        lambda *_: {"status": "unavailable", "reason": "Docker offline"},
    )
    output = chat.verify_chat_answer(
        "```python\nprint('hi')\n```",
        question="Write a script",
        project_id=None,
        model="m",
        cancel=threading.Event(),
    )
    assert "Docker verification: unavailable" in output
    assert "passed" not in output


def test_non_python_and_conceptual_answers_are_not_fake_verified():
    e = threading.Event()
    assert (
        chat.verify_chat_answer(
            "Polymorphism is...",
            question="Explain",
            project_id=None,
            model="m",
            cancel=e,
        )
        == "Polymorphism is..."
    )
    assert "Not run" in chat.verify_chat_answer(
        "```javascript\nconst x=1\n```",
        question="JS",
        project_id=None,
        model="m",
        cancel=e,
    )


def test_cancel_does_not_call_docker(monkeypatch):
    e = threading.Event()
    e.set()
    monkeypatch.setattr(
        chat.verify,
        "_verify",
        lambda *_: pytest.fail("Docker was invoked despite cancellation"),
    )
    response = "```python\nx = 1\n```"
    assert (
        chat.verify_chat_answer(
            response, question="code", project_id=None, model="m", cancel=e
        )
        == response
    )


def test_queue_runner_preserves_research_and_verifies_chat(monkeypatch):
    monkeypatch.setattr(
        queue, "run_ollama_queue_task", lambda *_: "```python\nx=1\n```"
    )
    called = []
    monkeypatch.setattr(
        chat, "verify_chat_answer", lambda answer, **kw: called.append(kw) or "VERIFIED"
    )
    import json

    payload = {"model": "m", "messages": [{"role": "user", "content": "hello"}]}
    assert (
        queue._run_chat_with_verification(json.dumps(payload), threading.Event())
        == "```python\nx=1\n```"
    )
    payload.update(verify_generated_code=True, question="repair", project_id=None)
    assert (
        queue._run_chat_with_verification(json.dumps(payload), threading.Event())
        == "VERIFIED"
    )
    assert called[0]["question"] == "repair"


def test_project_evidence_includes_real_line_numbers_and_ignores_env(
    monkeypatch, tmp_path: Path
):
    from catch.web import app

    (tmp_path / "scheduler.py").write_text(
        "def schedule_tasks(tasks):\n    for task in tasks:\n        print(task)\n"
    )
    (tmp_path / ".env").write_text("PRIVATE_TOKEN=do_not_send\n")
    monkeypatch.setattr(app, "project_source", lambda _: tmp_path)
    monkeypatch.setattr(app, "verify_tree", lambda _: None)
    evidence = queue._project_evidence("project", "repair scheduler.py schedule_tasks")
    assert "FILE scheduler.py" in evidence
    assert "L1: def schedule_tasks" in evidence
    assert "PRIVATE_TOKEN" not in evidence


@pytest.mark.asyncio
async def test_chat_submission_attaches_project_context_server_side(monkeypatch):
    import json

    from catch.web import app

    async def status():
        return {"ollama_running": True, "models": ["qwen3-coder:30b"]}

    class FakeQueue:
        def __init__(self):
            self.payload = None

        def submit(self, serialized):
            self.payload = json.loads(serialized)
            return {"id": "task-1", "status": "queued", "prompt": serialized}

    stub = FakeQueue()
    monkeypatch.setattr(app, "ai_chat_status", status)
    monkeypatch.setattr(
        queue,
        "_project_evidence",
        lambda *_: "FILE scheduler.py\nL1: def schedule(): pass",
    )
    monkeypatch.setattr(queue, "_queue_instance", lambda: stub)
    response = await queue.submit_chat_task(
        {
            "model": "qwen3-coder:30b",
            "message": "Fix scheduler.py",
            "project_id": "example",
        }
    )
    assert response == {"id": "task-1", "status": "queued"}
    assert stub.payload["verify_generated_code"] is True
    assert stub.payload["project_id"] == "example"
    assert any(
        "L1: def schedule" in item["content"] for item in stub.payload["messages"]
    )
    assert stub.payload["messages"][-1] == {
        "role": "user",
        "content": "Fix scheduler.py",
    }


def test_prime_oracle_rejects_always_true(monkeypatch):
    observed = []

    def fake_verify(candidate):
        functional = candidate / "kode_generated_functional_check/test_kode_behavior.py"
        assert functional.exists()
        assert "(-5, False)" in functional.read_text()
        assert "(97, True)" in functional.read_text()
        code = (candidate / "generated_answer.py").read_text()
        observed.append(code)
        passed = "return True" not in code
        return {
            "status": "passed" if passed else "failed",
            "counts": {"passed": 10 if passed else 1, "failed": 0 if passed else 9},
            "total": 10,
            "failures": [] if passed else ["test_expected_behavior: wrong primality"],
        }

    monkeypatch.setattr(chat.verify, "_verify", fake_verify)
    monkeypatch.setattr(
        chat.verify,
        "_repair",
        lambda *args: (
            "def is_prime(n):\n    return n >= 2 and all(n % k for k in range(2, int(n ** 0.5) + 1))\n"
        ),
    )
    result = chat.verify_chat_answer(
        "```python\ndef is_prime(n):\n    return True\n```",
        question="Implement is_prime(n) to check prime numbers",
        project_id=None,
        model="qwen",
        cancel=threading.Event(),
    )
    assert len(observed) == 2
    assert "9 independent behavioral cases passed in Docker" in result
    assert "Repairs: 1" in result


def test_unknown_contract_remains_syntax_only(monkeypatch):
    def fake_verify(candidate):
        assert not (candidate / "kode_generated_functional_check").exists()
        return {"status": "passed", "counts": {"passed": 1}, "total": 1}

    monkeypatch.setattr(chat.verify, "_verify", fake_verify)
    result = chat.verify_chat_answer(
        "```python\ndef transform(x):\n    return x\n```",
        question="Implement transform",
        project_id=None,
        model="qwen",
        cancel=threading.Event(),
    )
    assert "No project behavior or functional tests were verified" in result


def test_prime_oracle_accepts_function_name_without_extra_keyword():
    question = (
        "Implement is_prime(n). Return False for -5, 0, 1, 4, 25 "
        "and True for 2, 3, 17, 97."
    )
    cases = chat._functional_cases(question, "def is_prime(n):\n    return True\n")
    assert cases is not None
    assert cases[0] == "is_prime"
    assert cases[1] == [
        (-5, False),
        (0, False),
        (1, False),
        (2, True),
        (3, True),
        (4, False),
        (17, True),
        (25, False),
        (97, True),
    ]
