"""Evaluate candidate recommendations and save private aggregate summaries."""

from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.callouts import load_callouts
from pipeline.candidates import evaluate_all, opening_timing_stats, site_attack_stats
from pipeline.safe import report, report_error


def _safe_value(value: Any) -> int | float:
    """Convert an optional aggregate metric to a SAFE-compatible number."""
    return float(value) if isinstance(value, (int, float)) else 0.0


def _report_group(group: str, results: dict[str, dict[str, Any]]) -> None:
    """Print the approved pooled candidate values for one competition group."""
    for candidate in ("a20", "a40", "b", "bop", "c", "d", "f"):
        result = results[candidate]
        prefix = f"{group}.cand.{candidate}"
        report(f"{prefix}.model", _safe_value(result.get("model_rate")))
        report(f"{prefix}.base", _safe_value(result.get("base_rate")))
        report(f"{prefix}.n", int(result.get("model_n", 0)))
        report(f"{prefix}.base_n", int(result.get("base_n", 0)))
        report(f"{prefix}.units", int(result.get("units", 0)))
        report(f"{prefix}.diff", _safe_value(result.get("diff")))
        report(f"{prefix}.diff_lo", _safe_value(result.get("diff_lo")))
        report(f"{prefix}.diff_hi", _safe_value(result.get("diff_hi")))

    retake = results["e"]
    report(f"{group}.cand.e_model_mae", _safe_value(retake.get("model_mae")))
    report(f"{group}.cand.e_base_mae", _safe_value(retake.get("base_mae")))
    report(f"{group}.cand.e.n", int(retake.get("n", 0)))
    report(f"{group}.cand.e.base_n", int(retake.get("base_n", 0)))
    report(f"{group}.cand.e.units", int(retake.get("units", 0)))
    report(f"{group}.cand.e.diff", _safe_value(retake.get("diff")))
    report(f"{group}.cand.e.diff_lo", _safe_value(retake.get("diff_lo")))
    report(f"{group}.cand.e.diff_hi", _safe_value(retake.get("diff_hi")))


def main() -> int:
    """Read private rounds and write VCT/Game Changers candidate aggregates."""
    try:
        work_value = os.environ.get("C9_WORK_DIR")
        data_value = os.environ.get("STL_DATA_DIR")
        if not work_value or not data_value:
            raise ValueError("work and data directories are required")
        work_directory = Path(work_value).expanduser().resolve()
        data_directory = Path(data_value).expanduser().resolve()
        rounds_directory = work_directory / "rounds"
        zones_path = work_directory / "zones.json"
        callouts_path = work_directory / "callouts.json"
        metadata_path = data_directory / "val" / "series.csv"
        if not all(path.is_file() for path in (zones_path, callouts_path, metadata_path)):
            raise ValueError("zones, callouts, and series metadata are required")
        if not rounds_directory.is_dir():
            raise ValueError("rounds directory is required")

        zones = json.loads(zones_path.read_text(encoding="utf-8"))
        callouts = load_callouts(callouts_path)
        for map_name, map_info in callouts.items():
            if map_name in zones and isinstance(zones[map_name], dict):
                zones[map_name]["callouts"] = map_info["callouts"]

        rounds: list[dict[str, Any]] = []
        for rounds_path in sorted(rounds_directory.glob("*.json")):
            content = json.loads(rounds_path.read_text(encoding="utf-8"))
            if isinstance(content, list):
                rounds.extend(item for item in content if isinstance(item, dict))

        series_group: dict[str, str] = {}
        with metadata_path.open(encoding="utf-8", newline="") as metadata_file:
            for row in csv.DictReader(metadata_file):
                series_id = str(row.get("series_id", ""))
                event = str(row.get("event", ""))
                if not series_id:
                    continue
                if event.startswith(("VCT", "VALORANT")):
                    series_group[series_id] = "vct"
                elif event.startswith("Game Changers"):
                    series_group[series_id] = "gc"

        output: dict[str, Any] = {}
        for group in ("vct", "gc"):
            group_rounds = [
                row for row in rounds
                if series_group.get(str(row.get("series_id", ""))) == group
            ]
            results = evaluate_all(group_rounds, zones, callouts)
            unit_pairs = sorted(
                {
                    (str(item["team"]), str(item["map"]))
                    for item in results["a20"]["by_unit"]
                }
            )
            output[group] = {
                "candidates": results,
                "details": [
                    {
                        "team": team,
                        "map": map_name,
                        "site_attack": site_attack_stats(group_rounds, zones, team, map_name),
                        "opening_timing": opening_timing_stats(group_rounds, team, map_name),
                    }
                    for team, map_name in unit_pairs
                ],
            }
            _report_group(group, results)

        output_path = work_directory / "insights" / "candidates.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
            os.fchmod(output_file.fileno(), 0o600)
            json.dump(output, output_file, separators=(",", ":"), ensure_ascii=False)
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())