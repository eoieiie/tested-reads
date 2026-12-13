"""Run seeded same-group placebo evaluations and update validation metadata."""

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
from pipeline.jobs.candidates_job import _safe_value
from pipeline.history import history_for_group, load_history_settings
from pipeline.placebo import evaluate_group
from pipeline.safe import report, report_error
from pipeline.team_names import display_team_names, load_team_names


def _is_team_specific(feature: str, interval: Any, validated: bool) -> bool:
    """Apply the feature's directional, post-validation placebo criterion."""
    if not validated or not isinstance(interval, list) or len(interval) != 2:
        return False
    lower, upper = interval
    if not isinstance(lower, (int, float)) or not isinstance(upper, (int, float)):
        return False
    return upper < 0 if feature == "f" else lower > 0


def _apply_team_specific(validation: dict[str, Any], placebo: dict[str, Any]) -> None:
    """Attach validated team-specific flags to each measured group feature."""
    for group, group_validation in validation.items():
        features = group_validation.get("features", {})
        passed = set(group_validation.get("passed", []))
        placebo_features = placebo.get(group, {}).get("features", {})
        for feature, details in features.items():
            summary = placebo_features.get(feature, {})
            details["team_specific"] = _is_team_specific(
                feature,
                summary.get("real_minus_placebo_interval"),
                feature in passed,
            )
            if feature == "s":
                usable_classes: list[str] = []
                placebo_classes = summary.get("classes", {})
                for buy_class, class_details in details.get("classes", {}).items():
                    class_summary = placebo_classes.get(buy_class, {})
                    class_passed = (
                        isinstance(class_details.get("difference_interval"), list)
                        and len(class_details["difference_interval"]) == 2
                        and isinstance(class_details["difference_interval"][0], (int, float))
                        and class_details["difference_interval"][0] > 0
                    )
                    class_details["team_specific"] = _is_team_specific(
                        feature,
                        class_summary.get("real_minus_placebo_interval"),
                        class_passed,
                    )
                    if class_passed and class_details["team_specific"]:
                        usable_classes.append(buy_class)
                details["use_today_classes"] = usable_classes
                details["team_specific"] = bool(usable_classes)
            details["team_specific_check"] = {
                "real_edge": summary.get("real_difference"),
                "other_team_edge": summary.get("placebo_mean_difference"),
                "difference": summary.get("real_minus_placebo_difference"),
                "difference_interval": summary.get("real_minus_placebo_interval", [None, None]),
                "placebo_rate": summary.get("placebo_mean_rate"),
                "league_rate": summary.get("baseline_rate"),
            }
        group_validation["use_today_features"] = [
            feature
            for feature in ("a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x")
            if feature in passed and features.get(feature, {}).get("team_specific") is True
        ]


def _load_rounds(rounds_directory: Path, series_path: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Load extracted rounds and attach UTC-source scheduled starts and groups."""
    rounds: list[dict[str, Any]] = []
    for path in sorted(rounds_directory.glob("*.json")):
        content = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(content, list):
            rounds.extend(item for item in content if isinstance(item, dict))
    series_group: dict[str, str] = {}
    series_starts: dict[str, str] = {}
    series_events: dict[str, str] = {}
    with series_path.open(encoding="utf-8", newline="") as series_file:
        for row in csv.DictReader(series_file):
            series_id = str(row.get("series_id", ""))
            event = str(row.get("event", ""))
            if not series_id:
                continue
            series_events[series_id] = event
            if event.startswith(("VCT", "VALORANT")):
                series_group[series_id] = "vct"
            elif event.startswith("Game Changers"):
                series_group[series_id] = "gc"
            scheduled_start = str(row.get("scheduled_start", ""))
            if scheduled_start:
                series_starts[series_id] = scheduled_start
    for row in rounds:
        event = series_events.get(str(row.get("series_id", "")))
        if event:
            row["event"] = event
        start = series_starts.get(str(row.get("series_id", "")))
        if start:
            row["scheduled_start"] = start
    return rounds, series_group


def main() -> int:
    """Write private aggregate placebo summaries and validation decisions."""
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
        series_path = data_directory / "val" / "series.csv"
        teams_path = data_directory / "meta" / "teams.csv"
        candidates_path = work_directory / "insights" / "candidates.json"
        validation_path = work_directory / "insights" / "validation.json"
        required = (zones_path, callouts_path, series_path, teams_path, candidates_path, validation_path)
        if not all(path.is_file() for path in required) or not rounds_directory.is_dir():
            raise ValueError("rounds, metadata, candidates, and validation are required")

        zones = json.loads(zones_path.read_text(encoding="utf-8"))
        callouts = load_callouts(callouts_path)
        for map_name, map_info in callouts.items():
            if map_name in zones and isinstance(zones[map_name], dict):
                zones[map_name]["callouts"] = map_info["callouts"]
        rounds, series_group = _load_rounds(rounds_directory, series_path)
        metadata_names = load_team_names(teams_path)
        history_settings = load_history_settings(work_directory / "insights" / "history.json")
        candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
        validation = json.loads(validation_path.read_text(encoding="utf-8"))
        output: dict[str, Any] = {}
        for group in ("vct", "gc"):
            group_rounds = [
                row
                for row in rounds
                if series_group.get(str(row.get("series_id", ""))) == group
            ]
            display_names = display_team_names(group_rounds, metadata_names)
            group_candidates = candidates.get(group, {}).get("candidates", {})
            output[group] = evaluate_group(
                group_rounds,
                zones,
                callouts,
                group_candidates,
                team_names=display_names,
                history=history_for_group(history_settings, group) if group == "gc" else None,
            )
            for feature, summary in output[group]["features"].items():
                prefix = f"{group}.placebo.{feature}"
                report(f"{prefix}.real_rate", _safe_value(summary.get("real_rate")))
                report(f"{prefix}.baseline_rate", _safe_value(summary.get("baseline_rate")))
                report(f"{prefix}.real_difference", _safe_value(summary.get("real_difference")))
                report(f"{prefix}.placebo_mean_rate", _safe_value(summary.get("placebo_mean_rate")))
                report(f"{prefix}.placebo_mean_difference", _safe_value(summary.get("placebo_mean_difference")))
                report(f"{prefix}.paired_units", int(summary.get("paired_units", 0)))
                if feature == "s":
                    for buy_class, class_summary in summary.get("classes", {}).items():
                        class_prefix = f"{prefix}.{buy_class}"
                        report(f"{class_prefix}.real_rate", _safe_value(class_summary.get("real_rate")))
                        report(f"{class_prefix}.baseline_rate", _safe_value(class_summary.get("baseline_rate")))
                        report(f"{class_prefix}.placebo_mean_rate", _safe_value(class_summary.get("placebo_mean_rate")))
                        report(f"{class_prefix}.real_minus_placebo", _safe_value(class_summary.get("real_minus_placebo_difference")))
                        report(f"{class_prefix}.paired_units", int(class_summary.get("paired_units", 0)))

        _apply_team_specific(validation, output)
        output_path = work_directory / "insights" / "placebo.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
            os.fchmod(output_file.fileno(), 0o600)
            json.dump(output, output_file, separators=(",", ":"), ensure_ascii=False)
        descriptor = os.open(validation_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as validation_file:
            os.fchmod(validation_file.fileno(), 0o600)
            json.dump(validation, validation_file, separators=(",", ":"), ensure_ascii=False)
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())