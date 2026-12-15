"""Generate a reproducible Junie work log from Git commit messages."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path
from typing import NamedTuple


class Commit(NamedTuple):
    """The information recorded for one Junie commit."""

    date: str
    hash: str
    title: str
    verified: bool
    hand_step: bool
    checks: tuple[str, str, str, str, str]


def parse_verify(line: str) -> tuple[str, str, str, str, str]:
    """Extract only explicit check results from one verify line."""
    boundary = r"(?:(?!==|\b[A-Za-z_][A-Za-z0-9_]*\s+rc=).)*?"
    patterns = (
        r"\bpytest\s+rc=[0-9]+\s+([0-9]+)\s+passed\b",
        r"\btests_diff\s+rc=[0-9]+\s+tests:\s+functions\s+([0-9]+)\s*->\s*([0-9]+),\s*"
        r"asserts\s+([0-9]+)\s*->\s*([0-9]+),\s*" + boundary + r"\bdeleted files\s+([0-9]+)(?![\w.])",
        r"\bvitest\s+rc=[0-9]+(?![\w.])" + boundary + r"\bTests\s+([0-9]+)\s+passed\b",
        r"\bplaywright\s+rc=[0-9]+(?![\w.])" + boundary + r"(?<![\w.])([0-9]+)\s+passed\b",
        r"\bpublic_text\s+rc=([0-9]+)(?![\w.])",
    )
    matches = [re.search(pattern, line) for pattern in patterns]
    pytest, tests_diff, vitest, playwright, public_text = matches
    return (
        pytest.group(1) if pytest else "-",
        (f"functions {tests_diff.group(1)}->{tests_diff.group(2)}, "
         f"asserts {tests_diff.group(3)}->{tests_diff.group(4)}, "
         f"deleted files {tests_diff.group(5)}") if tests_diff else "-",
        vitest.group(1) if vitest else "-",
        playwright.group(1) if playwright else "-",
        f"rc {public_text.group(1)}" if public_text else "-",
    )


def read_commits(repo: Path) -> list[Commit]:
    """Read matching commits in Git's reverse history order."""
    result = subprocess.run(
        ["git", "-C", str(repo), "log", "--reverse", "-z", "--date=short", "--encoding=UTF-8",
         "--format=%ad%x00%H%x00%s%x00%b"],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    fields = result.stdout.split("\0")
    if fields[-1] == "":
        fields.pop()
    commits = []
    for index in range(0, len(fields), 4):
        date, commit_hash, subject, body = fields[index:index + 4]
        if not subject.startswith("[junie]"):
            continue
        verify = next((line[line.index("verify:"):] for line in body.splitlines() if "verify:" in line), None)
        hand_step = re.search(r"\bby hand\b|\bhand fix\b", body, re.IGNORECASE) is not None
        title = subject[len("[junie]"):].removeprefix(" ")
        title = re.sub(r"[^\x20-\x7e·]+", "?", title)
        title = title.replace("\\", "\\\\").replace("|", "\\|")
        commits.append(Commit(date, commit_hash, title, verify is not None, hand_step,
                              parse_verify(verify or "")))
    return commits


def render_log(repo: Path, commits: list[Commit]) -> str:
    """Render a deterministic Markdown document for the supplied history."""
    count = "0"
    if commits:
        count = subprocess.run(
            ["git", "-C", str(repo), "rev-list", "--count", commits[-1].hash],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout.strip()
    dates = (commits[0].date, commits[-1].date) if commits else ("-", "-")
    recorded = [[commit.checks[index] for commit in commits if commit.checks[index] != "-"]
                for index in range(5)]
    first_latest = [f"{values[0]} / {values[-1]}" if values else "- / -" for values in recorded]
    lines = [
        "# Junie log",
        "",
        "This project was built with Junie CLI run headless from task files, following the rules in `.junie/AGENTS.md`.",
        "Runs end on a finish line (build, pytest, test-diff guard, Vitest, Playwright and the public-text check);",
        "a chain script commits only when every check passes and writes the results into the commit message as a verify line.",
        "",
        f"- Junie commits: {len(commits)} of {count} repository commits through the last Junie commit",
        f"- First and last Junie commit dates: {dates[0]} / {dates[1]}",
        f"- Junie commits with a verify line: {sum(commit.verified for commit in commits)}",
        f"- Junie commits whose message notes a step done by hand: {sum(commit.hand_step for commit in commits)}",
        f"- pytest passed, first / latest: {first_latest[0]}",
        f"- Vitest passed, first / latest: {first_latest[2]}",
        f"- Playwright passed, first / latest: {first_latest[3]}",
        f"- Latest tests diff: {recorded[1][-1] if recorded[1] else '-'}",
        "- Regenerate: `python tools/junie_log.py`",
        "",
        "| Date | Hash | Title | pytest passed | tests diff | Vitest passed | Playwright passed | public text |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    lines.extend(f"| {commit.date} | {commit.hash[:7]} | {commit.title} | {' | '.join(commit.checks)} |"
                 for commit in commits)
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the generated log or check an existing file for freshness."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    output = args.output if args.output is not None else args.repo / "docs" / "JUNIE_LOG.md"
    content = render_log(args.repo, read_commits(args.repo)).encode("utf-8")
    if args.check:
        matches = output.is_file() and output.read_bytes() == content
        print("Junie log is up to date." if matches else "Junie log is missing or out of date.")
        return 0 if matches else 1
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())