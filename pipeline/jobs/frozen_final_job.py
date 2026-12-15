"""Score the frozen card rules once on the latest held-out match dates, then refuse reruns."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from pipeline.callouts import load_callouts
from pipeline.extract import backfill_sampling_gaps
from pipeline.frozen_final import LOCK_PATH, check_lock, evaluate_frozen, load_lock
from pipeline.safe import report, report_error

ROOT = Path(__file__).resolve().parent.parent.parent


def _group(event: str) -> str | None:
    """Map one event name to its competition group."""
    if event.startswith(("VCT", "VALORANT")):
        return "vct"
    if event.startswith("Game Changers"):
        return "gc"
    return None


def run(work_directory: Path, data_directory: Path, lock: dict[str, Any], root: Path = ROOT) -> dict[str, Any]:
    """Verify the lock, refuse a second scoring, and write one private result file."""
    changed = check_lock(lock, root)
    if changed:
        raise ValueError("rule files changed since the lock")
    result_path = work_directory / "insights" / "frozen_final.json"
    if result_path.exists():
        raise FileExistsError("the frozen final block was already scored")
    zones = json.loads((work_directory / "zones.json").read_text(encoding="utf-8"))
    callouts = load_callouts(work_directory / "callouts.json") if (work_directory / "callouts.json").is_file() else {}
    for map_name, map_info in callouts.items():
        if map_name in zones and isinstance(zones[map_name], dict):
            zones[map_name]["callouts"] = map_info["callouts"]
    rounds: list[dict[str, Any]] = []
    for path in sorted((work_directory / "rounds").glob("*.json")):
        content = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(content, list):
            rounds.extend(item for item in content if isinstance(item, dict))
    groups: dict[str, str] = {}
    starts: dict[str, str] = {}
    supplements: dict[str, str] = {}
    with (data_directory / "val" / "series.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            series_id, group = str(row.get("series_id", "")), _group(str(row.get("event", "")))
            if not series_id or group is None:
                continue
            groups[series_id] = group
            supplements[series_id] = str(row.get("ability_supplement", "") or "")
            if row.get("scheduled_start"):
                starts[series_id] = str(row["scheduled_start"])
    by_series: dict[str, list[dict[str, Any]]] = {}
    for row in rounds:
        series_id = str(row.get("series_id", ""))
        if series_id in starts:
            row["scheduled_start"] = starts[series_id]
        by_series.setdefault(series_id, []).append(row)
    for series_id, series_rounds in by_series.items():
        backfill_sampling_gaps(series_rounds, data_directory, supplements.get(series_id, ""))
    commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    output: dict[str, Any] = {"scored_at_commit": commit, "lock": lock, "groups": {}}
    for group in ("vct", "gc"):
        group_rounds = [row for row in rounds if groups.get(str(row.get("series_id", ""))) == group]
        output["groups"][group] = evaluate_frozen(group_rounds, callouts, lock["history"][group], zones=zones)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(result_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(output, handle, separators=(",", ":"))
    return output


def main() -> int:
    """Run the one-time frozen final scoring and report aggregates only."""
    try:
        work_value, data_value = os.environ.get("C9_WORK_DIR"), os.environ.get("STL_DATA_DIR")
        if not work_value or not data_value:
            raise ValueError("work and data directories are required")
        output = run(Path(work_value).expanduser().resolve(), Path(data_value).expanduser().resolve(), load_lock(LOCK_PATH))
        for group, result in output["groups"].items():
            for key in ("prior_matches", "final_matches", "final_rounds", "selected_cards", "cards", "team_maps"):
                report(f"{group}.frozen.{key}", result[key])
            for key in ("card", "league"):
                report(f"{group}.frozen.{key}.k", result[key]["k"])
                report(f"{group}.frozen.{key}.n", result[key]["n"])
            if result["difference"] is not None:
                report(f"{group}.frozen.difference", result["difference"])
                report(f"{group}.frozen.diff_lo", result["difference_interval"][0])
                report(f"{group}.frozen.diff_hi", result["difference_interval"][1])
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
