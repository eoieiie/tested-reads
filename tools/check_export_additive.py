"""Check that existing committed public JSON remains unchanged."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def compare_values(before: Any, after: Any) -> tuple[bool, int]:
    """Compare old values recursively and count newly added object keys."""
    if type(before) is not type(after):
        return False, 0
    if isinstance(before, dict):
        if not before.keys() <= after.keys():
            return False, 0
        count = len(after.keys() - before.keys())
        for key in before:
            valid, added = compare_values(before[key], after[key])
            if not valid:
                return False, 0
            count += added
        return True, count
    if isinstance(before, list):
        if len(before) != len(after):
            return False, 0
        count = 0
        for old, new in zip(before, after):
            valid, added = compare_values(old, new)
            if not valid:
                return False, 0
            count += added
        return True, count
    return before == after, 0


def check_exports(root: Path, ref: str = "HEAD") -> tuple[int, int, int]:
    """Compare committed public JSON to the worktree without exposing values."""
    directory = "web/public/data"
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", ref, "--", directory],
        cwd=root, capture_output=True, text=True, check=True,
    )
    compared = added = failures = 0
    for name in listing.stdout.splitlines():
        if not name.endswith(".json"):
            continue
        compared += 1
        try:
            old = subprocess.run(
                ["git", "show", f"{ref}:{name}"], cwd=root,
                capture_output=True, check=True,
            ).stdout
            before = json.loads(old)
            after = json.loads((root / name).read_bytes())
            valid, count = compare_values(before, after)
            if valid:
                added += count
            else:
                failures += 1
        except (OSError, ValueError, subprocess.CalledProcessError):
            failures += 1
    return compared, added, failures


def count_new_files(root: Path, ref: str = "HEAD") -> tuple[int, int]:
    """Count newly added public JSON files and team profiles without naming them."""
    directory = "web/public/data"
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", ref, "--", directory],
        cwd=root, capture_output=True, text=True, check=True,
    )
    existing = set(listing.stdout.splitlines())
    new = [path for path in (root / directory).rglob("*.json")
           if path.is_file() and path.relative_to(root).as_posix() not in existing]
    return len(new), sum(path.name == "profile.json" and path.parent.parent.name == "teams" for path in new)


def main(ref: str = "HEAD") -> int:
    """Print aggregate comparison counts and return a failure status when needed."""
    try:
        root = Path(subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True,
            text=True, check=True,
        ).stdout.strip())
        compared, added, failures = check_exports(root, ref)
        new_files, profiles = count_new_files(root, ref)
    except (OSError, subprocess.CalledProcessError):
        print("files compared: 0, new keys: 0, failures: 1")
        return 2
    print(f"files compared: {compared}, new keys: {added}, failures: {failures}")
    print(f"new files: {new_files}, profiles: {profiles}")
    for label, value in (("files_compared", compared), ("new_keys", added), ("failures", failures), ("new_files", new_files), ("profiles", profiles)):
        print(f"SAFE\tall.additive.{label}\tint\t{value}")
    return int(failures > 0)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        print("usage: check_export_additive.py [base-ref]", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else "HEAD"))