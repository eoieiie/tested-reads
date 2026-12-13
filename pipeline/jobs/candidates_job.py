"""Evaluate candidate recommendations and save private aggregate summaries."""

from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from statistics import median
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.callouts import load_callouts
from pipeline.candidates import _make_units, evaluate_all, opening_timing_stats, site_attack_stats
from pipeline.candidates2 import evaluate_candidates2
from pipeline.history import history_for_group, load_history_settings
from pipeline.safe import report, report_error
from pipeline.team_names import display_team_names, load_team_names


def _safe_value(value: Any) -> int | float:
    """Convert an optional aggregate metric to a SAFE-compatible number."""
    return float(value) if isinstance(value, (int, float)) else 0.0


def _report_group(group: str, results: dict[str, dict[str, Any]]) -> None:
    """Print the approved pooled candidate values for one competition group."""
    for candidate in (
        "a20", "a40", "b", "bop", "c", "d", "f",
        "p_att", "p_def", "p_util", "s", "q", "x",
    ):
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
        if candidate == "s":
            for buy_class, class_result in result.get("classes", {}).items():
                class_prefix = f"{prefix}.{buy_class}"
                report(f"{class_prefix}.model", _safe_value(class_result.get("model_rate")))
                report(f"{class_prefix}.base", _safe_value(class_result.get("base_rate")))
                report(f"{class_prefix}.n", int(class_result.get("model_n", 0)))
                report(f"{class_prefix}.base_n", int(class_result.get("base_n", 0)))
                report(f"{class_prefix}.diff", _safe_value(class_result.get("diff")))
                report(f"{class_prefix}.diff_lo", _safe_value(class_result.get("diff_lo")))
                report(f"{class_prefix}.diff_hi", _safe_value(class_result.get("diff_hi")))

    retake = results["e"]
    report(f"{group}.cand.e_model_mae", _safe_value(retake.get("model_mae")))
    report(f"{group}.cand.e_base_mae", _safe_value(retake.get("base_mae")))
    report(f"{group}.cand.e.n", int(retake.get("n", 0)))
    report(f"{group}.cand.e.base_n", int(retake.get("base_n", 0)))
    report(f"{group}.cand.e.units", int(retake.get("units", 0)))
    report(f"{group}.cand.e.diff", _safe_value(retake.get("diff")))
    report(f"{group}.cand.e.diff_lo", _safe_value(retake.get("diff_lo")))
    report(f"{group}.cand.e.diff_hi", _safe_value(retake.get("diff_hi")))


def _validation_group(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Summarize all measured candidates and determine their directional passes."""
    features: dict[str, dict[str, Any]] = {}
    passed: list[str] = []
    for feature in (
        "a20", "a40", "b", "bop", "c", "d", "e", "f",
        "p_att", "p_def", "p_util", "s", "q", "x",
    ):
        value = results.get(feature, {})
        lower, upper = value.get("diff_lo"), value.get("diff_hi")
        measured = {
            "model_rate": value.get("model_mae") if feature == "e" else value.get("model_rate"),
            "baseline_rate": value.get("base_mae") if feature == "e" else value.get("base_rate"),
            "difference_interval": [lower, upper],
            "n": int(value.get("model_n", value.get("n", 0))),
            "base_n": int(value.get("base_n", 0)),
        }
        if feature == "s":
            measured["classes"] = {
                buy_class: {
                    "model_rate": class_value.get("model_rate"),
                    "baseline_rate": class_value.get("base_rate"),
                    "difference_interval": [
                        class_value.get("diff_lo"),
                        class_value.get("diff_hi"),
                    ],
                    "n": int(class_value.get("model_n", 0)),
                    "base_n": int(class_value.get("base_n", 0)),
                }
                for buy_class, class_value in value.get("classes", {}).items()
            }
        features[feature] = measured
        if lower is None or upper is None:
            continue
        if feature == "s":
            passed_directionally = any(
                isinstance(class_result.get("difference_interval"), list)
                and len(class_result["difference_interval"]) == 2
                and isinstance(class_result["difference_interval"][0], (int, float))
                and class_result["difference_interval"][0] > 0
                for class_result in measured["classes"].values()
            )
        elif feature in {"e", "f"}:
            passed_directionally = upper < 0
        else:
            passed_directionally = lower > 0
        if passed_directionally:
            passed.append(feature)
    return {
        "features": features,
        "passed": passed,
        "use_today_features": [],
        "measured": 14,
        "not_built": ["First-duel location", "Next-round buy", "Retake timing"],
    }


def _baseline_audit(results: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Summarize per-unit league training sizes for the audited features."""
    audit: dict[str, dict[str, Any]] = {}
    for feature in ("a40", "c", "f"):
        sizes = [
            int(unit.get("baseline_n", 0))
            for unit in results.get(feature, {}).get("by_unit", [])
            if int(unit.get("baseline_n", 0)) > 0
        ]
        audit[feature] = {
            "unit_count": len(sizes),
            "mean": sum(sizes) / len(sizes) if sizes else None,
            "median": median(sizes) if sizes else None,
            "units_total": len(results.get(feature, {}).get("by_unit", [])),
            "unit": "casts" if feature == "c" else "rounds",
        }
    return audit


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
        teams_path = data_directory / "meta" / "teams.csv"
        if not all(path.is_file() for path in (zones_path, callouts_path, metadata_path, teams_path)):
            raise ValueError("zones, callouts, series, and team metadata are required")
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
        series_starts: dict[str, str] = {}
        series_events: dict[str, str] = {}
        with metadata_path.open(encoding="utf-8", newline="") as metadata_file:
            for row in csv.DictReader(metadata_file):
                series_id = str(row.get("series_id", ""))
                event = str(row.get("event", ""))
                scheduled_start = str(row.get("scheduled_start", ""))
                if not series_id:
                    continue
                series_events[series_id] = event
                if event.startswith(("VCT", "VALORANT")):
                    series_group[series_id] = "vct"
                elif event.startswith("Game Changers"):
                    series_group[series_id] = "gc"
                if scheduled_start:
                    series_starts[series_id] = scheduled_start

        for row in rounds:
            event = series_events.get(str(row.get("series_id", "")))
            if event:
                row["event"] = event
            scheduled_start = series_starts.get(str(row.get("series_id", "")))
            if scheduled_start:
                row["scheduled_start"] = scheduled_start
        metadata_names = load_team_names(teams_path)
        history_settings = load_history_settings(work_directory / "insights" / "history.json")

        output: dict[str, Any] = {}
        validation_output: dict[str, Any] = {}
        baseline_sizes: dict[str, Any] = {"cut": "scheduled_start", "groups": {}}
        for group in ("vct", "gc"):
            group_rounds = [
                row for row in rounds
                if series_group.get(str(row.get("series_id", ""))) == group
            ]
            history = history_for_group(history_settings, group)
            units = _make_units(group_rounds, history=history if group == "gc" else None)
            results = evaluate_all(group_rounds, zones, callouts, _units=units)
            results.update(evaluate_candidates2(group_rounds, zones, callouts, _units=units))
            baseline_audit = _baseline_audit(results)
            baseline_sizes["groups"][group] = baseline_audit
            validation_output[group] = _validation_group(results)
            unit_pairs = sorted(
                {
                    (str(item["team"]), str(item["map"]))
                    for item in results["a20"]["by_unit"]
                }
            )
            display_names = display_team_names(group_rounds, metadata_names)
            for result in results.values():
                for unit in result.get("by_unit", []):
                    unit["team"] = display_names.get(str(unit.get("team", "")), str(unit.get("team", "")))
            output[group] = {
                "history": history,
                "candidates": results,
                "baseline_audit": baseline_audit,
                "details": [
                    {
                        "team": display_names.get(team, team),
                        "map": map_name,
                        "site_attack": site_attack_stats(group_rounds, zones, team, map_name),
                        "opening_timing": opening_timing_stats(group_rounds, team, map_name),
                    }
                    for team, map_name in unit_pairs
                ],
            }
            _report_group(group, results)
            for feature, summary in baseline_audit.items():
                prefix = f"{group}.baseline.{feature}"
                report(f"{prefix}.units", int(summary["unit_count"]))
                report(f"{prefix}.mean", _safe_value(summary.get("mean")))
                report(f"{prefix}.median", _safe_value(summary.get("median")))

        output_path = work_directory / "insights" / "candidates.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
            os.fchmod(output_file.fileno(), 0o600)
            json.dump(output, output_file, separators=(",", ":"), ensure_ascii=False)
        validation_path = output_path.parent / "validation.json"
        descriptor = os.open(validation_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as validation_file:
            os.fchmod(validation_file.fileno(), 0o600)
            json.dump(validation_output, validation_file, separators=(",", ":"), ensure_ascii=False)
        baseline_path = output_path.parent / "baseline_sizes.json"
        descriptor = os.open(baseline_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as baseline_file:
            os.fchmod(baseline_file.fileno(), 0o600)
            json.dump(baseline_sizes, baseline_file, separators=(",", ":"), ensure_ascii=False)
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())