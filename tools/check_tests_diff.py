"""Ensure a change does not weaken the test suite relative to a Git ref."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

_MARKER_PATTERN = re.compile(r"pytest\.mark\.skip|pytest\.mark\.xfail|pytest\.skip\s*\(|\.only\s*\(")


def _git(arguments: list[str], root: Path) -> str:
    """Return text from a successful Git command in the selected worktree."""
    result = subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, check=True
    )
    return result.stdout


def _test_files_from_tree(ref: str, root: Path) -> dict[str, str]:
    """Read Python test files recorded in a Git tree."""
    paths = [
        name
        for name in _git(["ls-tree", "-r", "--name-only", ref, "--", "tests"], root).splitlines()
        if name.startswith("tests/") and name.endswith(".py")
    ]
    return {name: _git(["show", f"{ref}:{name}"], root) for name in paths}


def _test_files_from_worktree(root: Path) -> dict[str, str]:
    """Read current Python test files from the worktree."""
    directory = root / "tests"
    if not directory.is_dir():
        return {}
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(directory.rglob("*.py"))
        if path.is_file()
    }


def _counts(files: dict[str, str]) -> tuple[int, int, int]:
    """Count test functions, assert statements, and skip/only markers."""
    test_functions = 0
    assertions = 0
    markers = 0
    for source in files.values():
        tree = ast.parse(source)
        test_functions += sum(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
            for node in ast.walk(tree)
        )
        assertions += sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
        markers += len(_MARKER_PATTERN.findall(source))
    return test_functions, assertions, markers


def main(argv: list[str] | None = None) -> int:
    """Compare current tests against a base ref, defaulting to HEAD."""
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) > 1:
        print("usage: check_tests_diff.py [base-ref]", file=sys.stderr)
        return 2
    base_ref = arguments[0] if arguments else "HEAD"
    try:
        root = Path(_git(["rev-parse", "--show-toplevel"], Path.cwd()).strip())
        base_files = _test_files_from_tree(base_ref, root)
        current_files = _test_files_from_worktree(root)
        before = _counts(base_files)
        after = _counts(current_files)
    except (OSError, subprocess.CalledProcessError, SyntaxError, UnicodeError):
        print("unable to compare test files", file=sys.stderr)
        return 2

    deleted = sorted(set(base_files) - set(current_files))
    print(
        "tests: "
        f"functions {before[0]} -> {after[0]}, "
        f"asserts {before[1]} -> {after[1]}, "
        f"markers {before[2]} -> {after[2]}, "
        f"deleted files {len(deleted)}"
    )
    if deleted or after[0] < before[0] or after[1] < before[1] or after[2] > before[2]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())