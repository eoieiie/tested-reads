"""Compare GC history policies and persist the measured adoption decision."""

from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.callouts import load_callouts
from pipeline.candidates import _make_units, evaluate_all
from pipeline.candidates2 import evaluate_candidates2
from pipeline.export import export_data
from pipeline.history import choose_adopted_variant
from pipeline.jobs.candidates_job import _validation_group
from pipeline.jobs.placebo_job import _apply_team_specific
from pipeline.placebo import evaluate_group
from pipeline.safe import report, report_error
from pipeline.team_names import display_team_names, load_team_names, team_id

HISTORY_VARIANTS = ("na2026", "all", "recent:6", "recent:10", "days:180", "days:365")
_EXTRA_CANDIDATES = ("p_att", "p_def", "p_util", "s", "q", "x")


def _coverage_summary(
    output_directory: Path,
    set_i: set[tuple[str, str]],
    set_ii: set[tuple[str, str]],
    usable_features: set[str],
) -> dict[str, dict[str, Any]]:
    """Measure same-export Use today coverage for two fixed team-map sets."""
    exported: dict[tuple[str, str], dict[str, Any]] = {}
    teams_directory = output_directory / "teams"
    for path in teams_directory.rglob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(document, dict):
            key = (str(document.get("team", "")), str(document.get("map", "")).lower())
            exported[key] = document

    summary: dict[str, dict[str, Any]] = {}
    for label, team_maps in (("i", set_i), ("ii", set_ii)):
        covered = on_map_total = 0
        use_today_counts = {str(count): 0 for count in range(4)}
        for key in team_maps:
            cards = exported.get((key[0], key[1].lower()), {}).get("today", [])
            if not isinstance(cards, list):
                cards = []
            eligible = [
                card
                for card in cards
                if isinstance(card, dict)
                and card.get("scope") == "on_map"
                and str(card.get("feature", "")) in usable_features
            ]
            on_map_total += len(eligible)
            covered += bool(eligible)
            use_today_counts[str(min(3, len(cards)))] += 1
        count = len(team_maps)
        summary[label] = {
            "team_maps": count,
            "covered_team_maps": covered,
            "coverage_share": covered / count if count else 0.0,
            "mean_on_map_cards": on_map_total / count if count else 0.0,
            "use_today_counts": use_today_counts,
        }
    return summary


def _write_private_json(path: Path, value: dict[str, Any]) -> None:
    """Write one private aggregate JSON file with restrictive permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
        os.fchmod(output_file.fileno(), 0o600)
        json.dump(value, output_file, ensure_ascii=False, separators=(",", ":"))


def main() -> int:
    """Measure all GC history variants and persist only aggregate results."""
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
        if not rounds_directory.is_dir() or not all(
            path.is_file() for path in (zones_path, callouts_path, series_path, teams_path)
        ):
            raise ValueError("rounds, zones, callouts, series, and team metadata are required")

        zones = json.loads(zones_path.read_text(encoding="utf-8"))
        callouts = load_callouts(callouts_path)
        for map_name, map_info in callouts.items():
            if map_name in zones and isinstance(zones[map_name], dict):
                zones[map_name]["callouts"] = map_info["callouts"]

        series_group: dict[str, str] = {}
        series_events: dict[str, str] = {}
        series_info: dict[str, dict[str, str]] = {}
        with series_path.open(encoding="utf-8", newline="") as metadata_file:
            for record in csv.DictReader(metadata_file):
                series_id = str(record.get("series_id", ""))
                event = str(record.get("event", ""))
                if not series_id or not event.startswith("Game Changers"):
                    continue
                start = str(record.get("scheduled_start", ""))
                series_group[series_id] = "gc"
                series_events[series_id] = event
                series_info[series_id] = {
                    "event": event,
                    "date": start or str(record.get("date", "")),
                    "scheduled_start": start,
                }

        group_rounds: list[dict[str, Any]] = []
        for rounds_path in sorted(rounds_directory.glob("*.json")):
            content = json.loads(rounds_path.read_text(encoding="utf-8"))
            if not isinstance(content, list):
                continue
            for row in content:
                if not isinstance(row, dict):
                    continue
                series_id = str(row.get("series_id", ""))
                if series_id not in series_group:
                    continue
                row["event"] = series_events[series_id]
                start = series_info[series_id].get("scheduled_start")
                if start:
                    row["scheduled_start"] = start
                group_rounds.append(row)

        metadata_names = load_team_names(teams_path)
        names = display_team_names(group_rounds, metadata_names)
        na_series = {
            series_id
            for series_id, event in series_events.items()
            if event.startswith("Game Changers NA - ") and "2026" in event
        }
        na_rounds = [row for row in group_rounds if str(row.get("series_id", "")) in na_series]
        set_i: set[tuple[str, str]] = set()
        for row in na_rounds:
            map_key = str(row.get("map", "")).lower()
            players = row.get("players", {})
            if not isinstance(players, dict):
                continue
            for player in players.values():
                if not isinstance(player, dict) or not (team := team_id(player)):
                    continue
                if player.get("side") == "defender":
                    set_i.add((names.get(team, team), map_key))
        all_series_teams: dict[str, set[str]] = {}
        for row in group_rounds:
            players = row.get("players", {})
            if not isinstance(players, dict):
                continue
            teams = all_series_teams.setdefault(str(row.get("series_id", "")), set())
            teams.update(
                team_id(player)
                for player in players.values()
                if isinstance(player, dict) and team_id(player)
            )
        c9_opponents = {
            names.get(team, team)
            for teams in all_series_teams.values()
            if any(names.get(team, team) == "Cloud9 GC" for team in teams)
            for team in teams
            if names.get(team, team) != "Cloud9 GC"
        }
        set_ii = {team_map for team_map in set_i if team_map[0] in c9_opponents}
        if not group_rounds:
            raise ValueError("no extracted Game Changers rounds are available")

        comparisons: dict[str, dict[str, Any]] = {}
        variant_results: dict[str, dict[str, Any]] = {}
        insights_directory = work_directory / "insights"
        insights_directory.mkdir(parents=True, exist_ok=True)
        for variant in HISTORY_VARIANTS:
            units = _make_units(group_rounds, history=variant)
            candidates = evaluate_all(group_rounds, zones, callouts, _units=units)
            candidates.update(evaluate_candidates2(group_rounds, zones, callouts, _units=units))
            for candidate in candidates.values():
                for unit in candidate.get("by_unit", []):
                    unit["team"] = names.get(str(unit.get("team", "")), str(unit.get("team", "")))
            placebo = evaluate_group(
                group_rounds,
                zones,
                callouts,
                candidates,
                seeds=list(range(20)),
                team_names=names,
                history=variant,
            )
            validation_group = _validation_group(candidates)
            validation = {"vct": {}, "gc": validation_group}
            _apply_team_specific(validation, {"gc": placebo})

            c_result = candidates.get("c", {})
            c_placebo = placebo.get("features", {}).get("c", {})
            c_lower = c_result.get("diff_lo")
            placebo_interval = c_placebo.get("real_minus_placebo_interval", [None, None])
            team_specific = bool(
                isinstance(c_lower, (int, float))
                and c_lower > 0
                and isinstance(placebo_interval, list)
                and len(placebo_interval) == 2
                and isinstance(placebo_interval[0], (int, float))
                and placebo_interval[0] > 0
            )
            variant_report = {
                "c_model_rate": c_result.get("model_rate"),
                "c_league_rate": c_result.get("base_rate"),
                "c_difference": c_result.get("diff"),
                "c_difference_interval": [c_result.get("diff_lo"), c_result.get("diff_hi")],
                "c_n": int(c_result.get("model_n", 0)),
                "c_units": int(c_result.get("units", 0)),
                "c_placebo_real_minus_placebo_difference": c_placebo.get(
                    "real_minus_placebo_difference"
                ),
                "c_placebo_interval": placebo_interval,
                "c_team_specific": team_specific,
            }
            with TemporaryDirectory(prefix="history-export-", dir=insights_directory) as temporary:
                export_data(
                    group_rounds,
                    zones,
                    callouts,
                    {"vct": {}, "gc": {}},
                    {"vct": {"candidates": {}}, "gc": {"candidates": candidates}},
                    series_group,
                    series_info,
                    temporary,
                    team_metadata_names=metadata_names,
                    validation_data=validation,
                    history_settings={"vct": "all", "gc": variant},
                )
                coverage = _coverage_summary(
                    Path(temporary), set_i, set_ii, set(validation_group["use_today_features"])
                )
            variant_report["coverage_i_share"] = coverage["i"]["coverage_share"]
            variant_report["coverage_ii_share"] = coverage["ii"]["coverage_share"]
            variant_report["coverage"] = coverage
            comparisons[variant] = variant_report
            variant_results[variant] = {
                "candidates": candidates,
                "placebo": placebo,
                "use_today_features": validation_group["use_today_features"],
            }

        adopted, reason = choose_adopted_variant(comparisons)
        extra_candidates: dict[str, dict[str, Any]] = {}
        for label, variant in (("adopted", adopted), ("all", "all")):
            evaluated = variant_results[variant]
            extras: dict[str, Any] = {}
            placebo_features = evaluated["placebo"].get("features", {})
            for feature in _EXTRA_CANDIDATES:
                result = evaluated["candidates"].get(feature, {})
                placebo_result = placebo_features.get(feature, {})
                interval = placebo_result.get("real_minus_placebo_interval", [None, None])
                lower = result.get("diff_lo")
                extras[feature] = {
                    "model_rate": result.get("model_rate"),
                    "league_rate": result.get("base_rate"),
                    "difference_interval": [result.get("diff_lo"), result.get("diff_hi")],
                    "n": int(result.get("model_n", 0)),
                    "team_specific": bool(
                        isinstance(lower, (int, float))
                        and lower > 0
                        and isinstance(interval, list)
                        and len(interval) == 2
                        and isinstance(interval[0], (int, float))
                        and interval[0] > 0
                    ),
                }
            extra_candidates[label] = extras

        output = {
            "variants": comparisons,
            "adopted": adopted,
            "adoption_reason": reason,
            "adopted_use_today_features": variant_results[adopted]["use_today_features"],
            "extra_candidates": extra_candidates,
        }
        _write_private_json(insights_directory / "history_compare.json", output)
        _write_private_json(
            insights_directory / "history.json", {"gc": adopted, "vct": "all"}
        )
        report("gc.history_compare.variants", len(comparisons))
        report("gc.history_compare.adopted_set_i_maps", int(comparisons[adopted]["coverage"]["i"]["team_maps"]))
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())