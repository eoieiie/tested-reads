"""Tests for the test-suite regression guard."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_PYTHON = _ROOT / ".venv/bin/python"


def _make_committed_test_repo(tmp_path: Path, source: str) -> tuple[Path, Path]:
    repository = tmp_path / "test-repo"
    repository.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
    test_file = repository / "tests/test_sample.py"
    test_file.parent.mkdir()
    test_file.write_text(source, encoding="utf-8")
    subprocess.run(["git", "add", "tests/test_sample.py"], cwd=repository, check=True)
    environment = os.environ.copy()
    environment.update(
        {
            "GIT_AUTHOR_NAME": "Test Author",
            "GIT_AUTHOR_EMAIL": "test-author@example.invalid",
            "GIT_COMMITTER_NAME": "Test Author",
            "GIT_COMMITTER_EMAIL": "test-author@example.invalid",
        }
    )
    subprocess.run(
        ["git", "commit", "-qm", "base"], cwd=repository, env=environment, check=True
    )
    return repository, test_file


def _run_diff(repository: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(_PYTHON), str(_ROOT / "tools/check_tests_diff.py")],
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
    )


def test_check_tests_diff_catches_removed_test_file(tmp_path: Path) -> None:
    repository, test_file = _make_committed_test_repo(
        tmp_path, "def test_sample():\n    assert True\n"
    )
    test_file.unlink()

    result = _run_diff(repository)

    assert result.returncode == 1
    assert "deleted files 1" in result.stdout


def test_check_tests_diff_catches_removed_assert(tmp_path: Path) -> None:
    repository, test_file = _make_committed_test_repo(
        tmp_path, "def test_sample():\n    assert True\n"
    )
    test_file.write_text("def test_sample():\n    pass\n", encoding="utf-8")

    result = _run_diff(repository)

    assert result.returncode == 1
    assert "asserts 1 -> 0" in result.stdout


def test_check_tests_diff_catches_added_skip_marker(tmp_path: Path) -> None:
    repository, test_file = _make_committed_test_repo(
        tmp_path, "def test_sample():\n    pass\n"
    )
    skip_call = "pytest" + ".skip" + '("do not run")'
    test_file.write_text(f"def test_sample():\n    {skip_call}\n", encoding="utf-8")

    result = _run_diff(repository)

    assert result.returncode == 1
    assert "markers 0 -> 1" in result.stdout