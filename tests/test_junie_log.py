"""Tests for the Git-derived Junie work log."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tools.junie_log import main, parse_verify, read_commits, render_log


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "junie_log.py"


def git(repo: Path, *args: str, date: str | None = None) -> str:
    """Run Git against an isolated test repository."""
    env = os.environ.copy()
    if date is not None:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def commit(repo: Path, subject: str, body: str, day: int) -> str:
    """Create an empty synthetic commit and return its full hash."""
    git(repo, "commit", "--allow-empty", "-m", subject, "-m", body,
        date=f"2026-01-{day:02d}T12:00:00+00:00")
    return git(repo, "rev-parse", "HEAD")


def init_repo(repo: Path) -> None:
    """Initialize an isolated Git repository with a fake author."""
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Test Author")
    git(repo, "config", "user.email", "test@example.invalid")


def test_parse_verify_requires_exact_patterns_and_stays_within_checks() -> None:
    """Extract recorded values without borrowing counts from adjacent checks."""
    checks = parse_verify(
        "verify: == pytest rc=0 12 passed in 1s == tests_diff rc=1 tests: "
        "functions 3 -> 4, asserts 5 -> 6, markers 0 -> 0, deleted files 2 "
        "== build rc=0 == vitest rc=0 Tests  8 passed (8) "
        "== playwright rc=0 7 passed (1s) == public_text rc=3"
    )
    assert checks == ("12", "functions 3->4, asserts 5->6, deleted files 2", "8", "7", "rc 3")
    assert parse_verify("verify: pytest rc=0 2 failed == vitest rc=1 Tests 4 failed "
                        "== playwright rc=0 9 passed == public_text rc=0") == (
        "-", "-", "-", "9", "rc 0"
    )
    assert parse_verify("verify: vitest rc=1 other_check rc=0 Tests 3 passed "
                        "playwright rc=1 other_check rc=0 4 passed") == ("-", "-", "-", "-", "-")
    assert parse_verify("verify: pytest rc=0 12.5 passed == playwright rc=0 3.5 passed") == (
        "-", "-", "-", "-", "-"
    )
    assert parse_verify("verify: tests_diff rc=0 tests: functions 1 -> 2, asserts 3 -> 4, "
                        "deleted files 2.5 == public_text rc=1.5") == ("-", "-", "-", "-", "-")
    assert parse_verify("verify: pytest rc=0 \u0661\u0662 passed == vitest rc=0 Tests \u0663 passed "
                        "== playwright rc=0 \u0664 passed == public_text rc=\u0660") == (
        "-", "-", "-", "-", "-"
    )
    assert parse_verify("") == ("-", "-", "-", "-", "-")


def test_history_summary_and_table_use_only_junie_commits(tmp_path: Path) -> None:
    """Generate every field from synthetic commits and preserve history boundaries."""
    init_repo(tmp_path)
    commit(tmp_path, "Initial", "", 1)
    first = commit(tmp_path, "[junie] First | title", (
        "verify: == pytest rc=0 12 passed in 1s == tests_diff rc=0 tests: "
        "functions 3 -> 4, asserts 5 -> 6, markers 0 -> 0, deleted files 0 "
        "== vitest rc=0 Tests 8 passed == playwright rc=0 7 passed == public_text rc=0"
    ), 2)
    commit(tmp_path, "Not a Junie commit", "verify: pytest rc=0 999 passed", 3)
    missing = commit(tmp_path, "[junie] Missing checks", "no verification here", 4)
    last = commit(tmp_path, "[junie] Final \ud55c\uae00\t\uc81c\ubaa9", (
        "verify: == pytest rc=1 2 failed == tests_diff rc=0 tests: functions 4 -> 9, "
        "asserts 6 -> 11, markers 0 -> 0, deleted files 1 == vitest rc=0 Tests 10 passed "
        "== playwright rc=0 13 passed == public_text rc=2\n"
        "verify: pytest rc=0 999 passed"
    ), 5)
    commits = read_commits(tmp_path)
    text = render_log(tmp_path, commits)
    assert len(commits) == 3
    assert "- Junie commits: 3 of 5 repository commits through the last Junie commit" in text
    assert "- First and last Junie commit dates: 2026-01-02 / 2026-01-05" in text
    assert "- Junie commits with a verify line: 2" in text
    assert "- pytest passed, first / latest: 12 / 12" in text
    assert "- Vitest passed, first / latest: 8 / 10" in text
    assert "- Playwright passed, first / latest: 7 / 13" in text
    assert "- Latest tests diff: functions 4->9, asserts 6->11, deleted files 1" in text
    assert "- Regenerate: `python tools/junie_log.py`" in text
    assert f"| 2026-01-02 | {first[:7]} | First \\| title | 12 | functions 3->4, asserts 5->6, deleted files 0 | 8 | 7 | rc 0 |" in text
    assert f"| 2026-01-04 | {missing[:7]} | Missing checks | - | - | - | - | - |" in text
    assert f"| 2026-01-05 | {last[:7]} | Final ? | - |" in text
    assert "999" not in text
    assert "[junie]" not in text
    assert all(ord(char) < 128 or char == "·" for char in text)
    assert render_log(tmp_path, read_commits(tmp_path)) == text
    commit(tmp_path, "Unrelated later change", "", 6)
    assert render_log(tmp_path, read_commits(tmp_path)) == text


def test_empty_junie_history_and_main_check(tmp_path: Path, capsys) -> None:
    """Handle no matching commits, output selection, and stale or missing files."""
    init_repo(tmp_path)
    commit(tmp_path, "Initial", "", 1)
    assert read_commits(tmp_path) == []
    text = render_log(tmp_path, [])
    assert "- Junie commits: 0 of 0 repository commits through the last Junie commit" in text
    assert "- First and last Junie commit dates: - / -" in text
    assert "- pytest passed, first / latest: - / -" in text
    assert "- Latest tests diff: -" in text
    output = tmp_path / "custom" / "log.md"
    args = ["--repo", str(tmp_path), "--output", str(output)]
    assert main([*args, "--check"]) == 1
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert main(args) == 0
    assert output.read_text(encoding="utf-8") == text
    assert main([*args, "--check"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1
    output.write_text("stale\n", encoding="utf-8")
    assert main([*args, "--check"]) == 1
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert output.read_text(encoding="utf-8") == "stale\n"


def test_cli_default_output_and_readme_expectations(tmp_path: Path) -> None:
    """Exercise the executable and document the project's build process."""
    init_repo(tmp_path)
    commit(tmp_path, "[junie] Work", "", 1)
    missing = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(tmp_path), "--check"],
                             capture_output=True, text=True)
    assert missing.returncode == 1
    assert len(missing.stdout.splitlines()) == 1
    subprocess.run([sys.executable, str(SCRIPT), "--repo", str(tmp_path)], check=True)
    result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(tmp_path), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0
    assert len(result.stdout.splitlines()) == 1
    assert (tmp_path / "docs" / "JUNIE_LOG.md").is_file()
    readme = (SCRIPT.parent.parent / "README.md").read_text(encoding="utf-8")
    section = readme.split("## How it was built", 1)[1].split("\n## ", 1)[0]
    assert "Cloud9 x JetBrains" in section
    assert "Sky's The Limit" in section
    assert "Junie CLI" in section and "headless" in section and "task files" in section
    assert ".junie/AGENTS.md" in section
    assert "tools/check_tests_diff.py" in section and "tests only move forward" in section
    assert "docs/JUNIE_LOG.md" in section and "tools/junie_log.py" in section
    assert "date, title and check results" in section

def test_inline_verify_after_a_hand_note_is_parsed_and_counted(tmp_path: Path) -> None:
    init_repo(tmp_path)
    commit(tmp_path, "[junie] Chain run", "verify: == pytest rc=0 5 passed in 1s", 1)
    commit(tmp_path, "[junie] Hand run", (
        "Run hit the time limit; verify run by hand. verify: == pytest rc=0 7 passed in 1s "
        "== vitest rc=0 Tests 3 passed == playwright rc=0 2 passed == public_text rc=0"
    ), 2)
    commits = read_commits(tmp_path)
    assert [c.verified for c in commits] == [True, True]
    assert [c.hand_step for c in commits] == [False, True]
    assert commits[1].checks == ("7", "-", "3", "2", "rc 0")
    text = render_log(tmp_path, commits)
    assert "- Junie commits with a verify line: 2" in text
    assert "- Junie commits whose message notes a step done by hand: 1" in text
