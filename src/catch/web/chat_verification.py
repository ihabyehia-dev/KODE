"""Automatic, bounded Docker checks for Python code generated in KODE chat.

This module operates on throwaway snapshots only.  It never updates an imported
project, accepts an executable command from the model, or runs user code on the
host.  A passing syntax check is never represented as passing project tests.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from catch.web import auto_verify_api as verify

# Only fenced Python source is a safe, unambiguous candidate for this runner.
_PYTHON = re.compile(r"```(?:python|py)[^\n`]*\r?\n(.*?)\r?\n```", re.I | re.S)
_FENCE = re.compile(r"```[^\n`]*\r?\n", re.I)
_PY_PATH = re.compile(r"(?<![\w./-])([\w.-]+(?:/[\w.-]+)*\.py)(?![\w./-])", re.I)
_MAX_CODE = 16_000
_MAX_REPAIRS = 3


def _python_blocks(response: str) -> list[re.Match[str]]:
    return list(_PYTHON.finditer(response))


def _candidate_path(source: Path, question: str) -> str | None:
    """Require an unambiguous existing Python file named in the user's request.

    A model's response cannot select a destination or authorize a write.
    """
    mentions = {value.casefold() for value in _PY_PATH.findall(question)}
    if not mentions:
        return None
    matches: set[str] = set()
    for file in source.rglob("*.py"):
        if not file.is_file():
            continue
        relative = file.relative_to(source).as_posix()
        if relative.casefold() in mentions or file.name.casefold() in mentions:
            matches.add(relative)
    return next(iter(matches)) if len(matches) == 1 else None


def _syntax_check(candidate: Path, relative_path: str) -> None:
    """Write a tiny syntactic test, executed by pytest inside Docker only."""
    test_dir = candidate / "kode_generated_syntax_check"
    test_dir.mkdir(exist_ok=False)
    (test_dir / "test_kode_syntax.py").write_text(
        "import ast\nfrom pathlib import Path\n\n"
        "def test_generated_source_parses():\n"
        f"    file = Path(__file__).resolve().parents[1] / {json.dumps(relative_path)}\n"
        "    ast.parse(file.read_text(encoding='utf-8'), filename=str(file))\n",
        encoding="utf-8",
    )


def _functional_cases(
    question: str, source: str
) -> tuple[str, list[tuple[int, bool]]] | None:
    """Return independently specified, deterministic cases for a narrow contract.

    Never derive expected values from model-produced code. Unknown contracts
    intentionally fall back to syntax-only verification.
    """
    import ast

    if not re.search(r"\bis_prime\b", question, re.I):
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    if not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "is_prime"
        for node in tree.body
    ):
        return None
    values = (-5, 0, 1, 2, 3, 4, 17, 25, 97)

    def expected(n: int) -> bool:
        return n >= 2 and all(n % k for k in range(2, int(n**0.5) + 1))

    return "is_prime", [(n, expected(n)) for n in values]


def _functional_check(
    candidate: Path, relative_path: str, cases: tuple[str, list[tuple[int, bool]]]
) -> None:
    """Write independently derived behavioral assertions to a throwaway tree."""
    function, expectations = cases
    test_dir = candidate / "kode_generated_functional_check"
    test_dir.mkdir(exist_ok=False)
    (test_dir / "test_kode_behavior.py").write_text(
        "import importlib.util\nfrom pathlib import Path\nimport pytest\n\n"
        f"TARGET = Path(__file__).resolve().parents[1] / {json.dumps(relative_path)}\n"
        "@pytest.fixture(scope='module')\n"
        "def module():\n"
        "    spec = importlib.util.spec_from_file_location('kode_generated_target', TARGET)\n"
        "    assert spec is not None and spec.loader is not None\n"
        "    result = importlib.util.module_from_spec(spec)\n"
        "    spec.loader.exec_module(result)\n"
        "    return result\n\n"
        f"@pytest.mark.parametrize('value,expected', {expectations!r})\n"
        "def test_expected_behavior(module, value, expected):\n"
        f"    assert {function!r} in vars(module)\n"
        f"    assert getattr(module, {function!r})(value) is expected\n",
        encoding="utf-8",
    )


def _result_footer(
    status: str,
    report: dict[str, Any] | None,
    *,
    project_tested: bool,
    repairs: int,
    block_count: int,
    functional_tests: int = 0,
    reason: str = "",
) -> str:
    extra = (
        f" Only 1 of {block_count} Python code blocks was checked."
        if block_count > 1
        else ""
    )
    if status == "passed" and report:
        counts = report.get("counts") or {}
        passed = counts.get("passed", 0)
        skipped = counts.get("skipped", 0)
        if functional_tests:
            detail = f"{functional_tests} independent behavioral cases passed in Docker"
            scope = "Coverage is limited to the specified function and cases; passing does not prove general correctness."
        elif project_tested:
            detail = f"{passed} pytest checks passed in Docker on the temporary project"
            if skipped:
                detail += f"; {skipped} skipped"
            scope = (
                "A syntax test was supplied, but test discovery and behavioral coverage "
                "depend on the project's pytest configuration. Passing is not proof of correctness."
            )
        else:
            detail = "Python syntax check passed in Docker"
            scope = "No project behavior or functional tests were verified."
        return f"\n\n---\n**Docker verification:** {detail}. {scope} Repairs: {repairs}.{extra}"
    if status == "cancelled":
        return "\n\n---\n**Docker verification:** Cancelled. No project files were changed."
    detail = reason or ((report or {}).get("reason") or "Tests did not pass.")
    details = ""
    if report:
        failures = report.get("failures") or []
        if failures:
            details = "\n\n" + "\n".join(
                f"- {str(failure)[:450]}" for failure in failures[:3]
            )
    return (
        f"\n\n---\n**Docker verification: {status}.** "
        f"{str(detail)[:350]} No project files were changed. "
        f"Repairs attempted: {repairs}.{extra}{details}"
    )


def verify_chat_answer(
    answer: str,
    *,
    question: str,
    project_id: str | None,
    model: str,
    cancel: threading.Event,
    progress: Callable[[str, int], None] | None = None,
) -> str:
    """Check one generated Python implementation and repair it up to 3 times.

    Any untestable response remains usable but is clearly labeled unverified.
    Conceptual answers do not require Docker because there is no code to test.
    """
    blocks = _python_blocks(answer)
    if not blocks:
        if _FENCE.search(answer):
            return answer + (
                "\n\n---\n**Docker verification:** Not run. "
                "Automatic chat verification currently supports fenced Python code only."
            )
        return answer
    if cancel.is_set():
        return answer
    match = max(blocks, key=lambda item: len(item.group(1)))
    content = match.group(1).strip("\n") + "\n"
    if len(content.encode("utf-8")) > _MAX_CODE:
        return answer + _result_footer(
            "unavailable",
            None,
            project_tested=False,
            repairs=0,
            block_count=len(blocks),
            reason="Generated Python code exceeds the 16 KB verification limit.",
        )
    report: dict[str, Any] | None = None
    attempt = 0
    project_tested = False
    last_good_content = content
    functional_tests = 0
    try:
        verify._check_content(content)
        with tempfile.TemporaryDirectory(prefix="kode-chat-verify-") as directory:
            candidate = Path(directory) / "candidate"
            target_path = "generated_answer.py"
            if project_id:
                from catch.web import app as api

                with api.LOCK:
                    source = api.project_source(project_id)
                    api.verify_tree(source)
                    matching_path = _candidate_path(source, question)
                    if matching_path:
                        shutil.copytree(source, candidate)
                        target_path = matching_path
                        project_tested = True
                    else:
                        candidate.mkdir()
            else:
                candidate.mkdir()
            _syntax_check(candidate, target_path)
            # Only standalone code gets the narrow deterministic oracle.
            # Project tests remain authoritative for imported projects.
            if not project_tested:
                cases = _functional_cases(question, content)
                if cases:
                    _functional_check(candidate, target_path, cases)
                    functional_tests = len(cases[1])
            for attempt in range(_MAX_REPAIRS + 1):
                if cancel.is_set():
                    return answer + _result_footer(
                        "cancelled",
                        report,
                        project_tested=project_tested,
                        repairs=max(0, attempt - 1),
                        block_count=len(blocks),
                    )
                verify._check_content(content)
                if progress:
                    progress("verifying", attempt + 1)
                (candidate / target_path).write_text(
                    content, encoding="utf-8", newline=""
                )
                report = verify._verify(candidate)
                last_good_content = content
                if cancel.is_set():
                    return answer + _result_footer(
                        "cancelled",
                        report,
                        project_tested=project_tested,
                        repairs=attempt,
                        block_count=len(blocks),
                        functional_tests=functional_tests,
                    )
                if report["status"] == "passed":
                    answer = (
                        answer[: match.start(1)]
                        + content.rstrip("\n")
                        + answer[match.end(1) :]
                    )
                    return answer + _result_footer(
                        "passed",
                        report,
                        project_tested=project_tested,
                        repairs=attempt,
                        block_count=len(blocks),
                        functional_tests=functional_tests,
                    )
                if report["status"] != "failed" or attempt == _MAX_REPAIRS:
                    break
                if progress:
                    progress("repairing", attempt + 1)
                content = verify._repair(
                    model, target_path, question, content, report, cancel
                )
            # Keep the most recently tested candidate, not an untested repair.
            if last_good_content != match.group(1).strip("\n") + "\n":
                answer = (
                    answer[: match.start(1)]
                    + last_good_content.rstrip("\n")
                    + answer[match.end(1) :]
                )
            status = report.get("status", "unavailable") if report else "unavailable"
            reason = (
                "Project tests failed."
                if status == "failed" and project_tested
                else "Docker could not verify the generated code."
            )
            if status == "failed" and not project_tested:
                reason = (
                    "Functional tests failed."
                    if functional_tests
                    else "The Docker Python syntax check failed."
                )
            return answer + _result_footer(
                status,
                report,
                project_tested=project_tested,
                repairs=min(attempt, _MAX_REPAIRS),
                block_count=len(blocks),
                functional_tests=functional_tests,
                reason=reason,
            )
    except Exception as exc:
        # Never claim success when Docker, source inspection, or repair fails.
        return answer + _result_footer(
            "unavailable",
            report,
            project_tested=project_tested,
            repairs=min(attempt, _MAX_REPAIRS),
            block_count=len(blocks),
            functional_tests=functional_tests,
            reason=f"Verification could not finish ({type(exc).__name__}).",
        )
