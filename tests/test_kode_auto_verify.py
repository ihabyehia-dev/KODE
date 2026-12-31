"""Regression tests for opt-in Auto-Verify & Repair safety gates."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from catch.web import auto_verify_api as verify


def test_rejects_empty_and_markdown_output():
    for content in ("", "  ", "```python\nx=1\n```", "abc\x00def"):
        with pytest.raises(ValueError):
            verify._check_content(content)


def test_no_test_cases_never_claim_passed(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        verify, "DockerBackend", lambda _: SimpleNamespace(is_available=lambda: True)
    )
    fake = SimpleNamespace(
        report_complete=True,
        tests=(),
        counts={
            "passed": 0,
            "failed": 0,
            "error": 0,
            "skipped": 0,
            "xfail": 0,
            "xpass": 0,
        },
        execution=SimpleNamespace(exit_code=5),
        error="",
    )
    monkeypatch.setattr(verify, "run_pytest", lambda *args, **kwargs: fake)
    assert verify._verify(tmp_path)["status"] != "passed"


def test_missing_docker_never_claims_success(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        verify, "DockerBackend", lambda _: SimpleNamespace(is_available=lambda: False)
    )
    assert verify._verify(tmp_path)["status"] == "unavailable"


def test_bounded_repairs_and_cancellation():
    assert verify.VerifyRequest(
        path="a.py",
        content="x=1",
        expected_sha256="a" * 64,
        model="qwen",
        max_repairs=3,
    )
    with pytest.raises(ValueError):
        verify.VerifyRequest(
            path="a.py",
            content="x=1",
            expected_sha256="a" * 64,
            model="qwen",
            max_repairs=4,
        )
    with pytest.raises(HTTPException) as error:
        verify.cancel_verification("missing")
    assert error.value.status_code == 409
