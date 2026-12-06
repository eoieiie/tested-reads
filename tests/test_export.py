"""Tests for safe, deterministic static aggregate exports."""

from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path

import pytest

from pipeline.export import (
    ExportError,
    _item_layer,
    _map_layer,
    _operator_layers,
    _recommendation_summary,
    _self_scout_copy,
    _coverage_stats,
    _data_period,
    _event_coverage,
    _spot_marker,
    _today_scopes,
    assign_slugs,
    export_data,
    map_document,
    slugify,
    validate_files,
)

_ROOT = Path(__file__).resolve().parents[1]
_ZONES = {
    "testmap": {
        "sites": [
            {"letter": "A", "x": 0, "y": 0},
            {"letter": "B", "x": 10_000, "y": 10_000},
        ],
        "callouts": [],
    }
}
_CALLOUTS = {
    "testmap": {
        "transform": {"xm": 0.0001, "ym": 0.0001, "xa": 0, "ya": 0},
        "callouts": [
            {"x": 0, "y": 0, "super": "A", "region": "A Main"},
            {"x": 10_000, "y": 10_000, "super": "B", "region": "B Main"},
        ],
    }
}


def _round(game: int, number: int, defending: str) -> dict[str, object]:
    """Return a fake extracted round with two opposing teams."""
    players: dict[str, dict[str, object]] = {}
    positions: dict[str, list[int]] = {}
    attacking = "Bravo" if defending == "Alpha" else "Alpha"
    zone_position = [100, 100] if defending == "Alpha" else [9_900, 9_900]
    for team, side in ((defending, "defender"), (attacking, "attacker")):
        for index in range(5):
            player_id = f"{team.lower()}_player_{index}"
            players[player_id] = {
                "name": f"{team} Player {index}",
                "team_name": team,
                "side": side,
                "agent": "jett" if index == 0 else "omen",
                "has_operator": index == 0 and number == 1,
                "loadout_value": 4_000,
            }
            if side == "defender":
                positions[player_id] = zone_position
    return {
        "series_id": "fake-series",
        "game_id": f"fake-game-{game}",
        "game_index": game,
        "map": "testmap",
        "round_number": number,
        "started_at": f"2026-01-0{game + 1}T00:00:00Z",
        "buy_end": float(game * 100 + number),
        "players": players,
        "samples": {"t15": positions, "t30": positions},
        "plant": [0, 0],
        "winner_side": "attacker" if number % 2 else "defender",
        "first_kill": {"killer_side": "attacker" if number % 2 else "defender", "t": 10},
        "deaths": {},
        "casts": [],
    }


def _export_inputs() -> tuple[list[dict[str, object]], dict[str, object], dict[str, object], dict[str, object], dict[str, object]]:
    """Create two maps of fake competition data sufficient for holdout export."""
    rounds = []
    for game in range(2):
        for number, defending in enumerate(("Alpha", "Alpha", "Bravo", "Bravo"), start=1):
            rounds.append(_round(game, number, defending))
    metrics = {
        "vct": {
            "holdout": {"strong": {"card": 0.8, "agent": 0.5, "diff_lo": 0.1, "diff_hi": 0.4, "rounds": 8}},
            "habits": [
                {"team": "Alpha", "map": "testmap", "player": "Alpha Player 0", "agent": "jett", "zone": "A", "label": "Strong", "share": 1.0}
            ],
            "operator_presets": [
                {"team": "Alpha", "map": "testmap", "holder": "Alpha Player 0", "agent": "jett", "holder_n": 1}
            ],
        },
        "gc": {},
    }
    candidates = {
        "vct": {
            "candidates": {
                feature: {
                    "model_rate": 0.6,
                    "base_rate": 0.4,
                    "diff_lo": 0.05,
                    "diff_hi": 0.35,
                    "model_n": 8,
                }
                for feature in ("a40", "c", "f")
            }
        },
        "gc": {"candidates": {}},
    }
    return rounds, _ZONES, _CALLOUTS, metrics, candidates


def test_slug_rules_are_ascii_deterministic_and_collision_safe() -> None:
    assert slugify("Cloud9 x JetBrains!") == "cloud9-x-jetbrains"
    assert slugify("東京") == "team"
    slugs = assign_slugs([("vct", "Alpha"), ("gc", "Alpha"), ("gc", "Bravo")])
    assert slugs[("gc", "Alpha")] == "alpha"
    assert slugs[("vct", "Alpha")] == "alpha-2"
    assert slugs[("gc", "Bravo")] == "bravo"


def test_map_document_keeps_only_cells_with_at_least_two_observations() -> None:
    rounds = [
        {"map": "testmap", "samples": {"t15": {"p1": [100, 100]}, "t30": {"p1": [100, 100]}}},
        {"map": "testmap", "samples": {"t15": {"p2": [200, 200]}, "t30": {"p3": [9_900, 9_900]}}},
    ]

    document = map_document("testmap", rounds, _ZONES["testmap"], _CALLOUTS["testmap"], grid=160)

    assert document["grid"] == 160
    assert document["cells"]
    assert all(count >= 2 for _i, _j, count in document["cells"])
    assert document["sites"][0] == {"letter": "A", "u": 0.0, "v": 0.0}
    assert document["callouts"][0]["name"] == "A Main"


def test_export_safety_rejects_uuid_long_id_and_lines_without_k_n() -> None:
    fake_uuid = "-".join(("a" * 8, "b" * 4, "c" * 4, "d" * 4, "e" * 12))
    with pytest.raises(ExportError, match="private identifier"):
        validate_files({"bad.json": json.dumps({"team": fake_uuid}).encode("utf-8")})
    with pytest.raises(ExportError, match="private identifier"):
        validate_files({"bad.json": b'{"player_id":"123456"}'})
    with pytest.raises(ExportError, match="omits k/n"):
        validate_files({"bad.json": b'{"k":2,"n":4,"line":"An observation."}'})
    assert validate_files({"ok.json": b'{"k":2,"n":4,"line":"2/4 rounds."}'}) > 0
    assert validate_files({"aggregate.json": b'{"rate":0.123456}'}) > 0


def test_export_safety_rejects_standalone_long_numbers_in_public_text() -> None:
    for field in ("headline", "stat", "detail", "plan", "line", "note", "summary", "summaries"):
        document = json.dumps({"k": 13, "n": 26, field: "53367 won 13/26 rounds."}).encode("utf-8")
        with pytest.raises(ExportError, match="long number in public text"):
            validate_files({"bad.json": document})

    assert validate_files(
        {
            "ok.json": (
                '{"headline":"2026 season at 12:45",'
                '"stat":"1234/5678 · 42%",'
                '"detail":"Won 13/26 rounds."}'
            ).encode("utf-8")
        }
    ) > 0


def test_export_safety_enforces_per_file_and_total_size_limits() -> None:
    with pytest.raises(ExportError, match="300 KB"):
        validate_files({"large.json": b"x" * (300 * 1024 + 1)})
    with pytest.raises(ExportError, match="20 MB"):
        validate_files({f"part-{index}.json": b"x" * (300 * 1024) for index in range(70)})


def test_map_layers_bin_minimap_points_and_attach_optional_markers() -> None:
    layer = _map_layer([(100, 100), (10_000, 10_000)], _CALLOUTS["testmap"], spot_name="A Main", site="A")

    assert layer == {
        "name": "",
        "grid": 64,
        "cells": [[0, 0, 1], [63, 63, 1]],
        "spot": {"u": 0.0, "v": 0.0, "name": "A Main"},
        "site": "A",
    }
    assert _spot_marker(_CALLOUTS["testmap"], "missing") is None


def test_item_and_operator_layers_use_the_requested_source_samples() -> None:
    player = {"name": "Alpha Player", "team_id": "alpha", "team_name": "Old Alpha", "side": "defender", "agent": "jett", "has_operator": True}
    row = {
        "map": "testmap",
        "players": {"p1": player},
        "samples": {"t10": {"p1": [10_000, 10_000]}, "t15": {"p1": [100, 100]}, "t30": {"p1": [10_000, 10_000]}, "t40": {"p1": [100, 100]}},
        "casts": [
            {"player": "p1", "ability": "turret", "t": 20, "x": 100, "y": 100},
            {"player": "p1", "ability": "turret", "t": 21, "x": 10_000, "y": 10_000},
        ],
        "deaths": {},
    }
    rounds = [row]
    utility = _item_layer(
        {"kind": "utility", "player": "Alpha Player", "agent": "jett", "ability": "turret", "spot": "A Main"},
        rounds,
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )
    attack = _item_layer(
        {"kind": "attack_plan", "site": "A"}, rounds, _ZONES, _CALLOUTS["testmap"], "alpha", "testmap"
    )
    habit = _item_layer(
        {"kind": "habit", "player": "Alpha Player", "agent": "jett", "zone": "A"},
        rounds,
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )
    operator = _operator_layers(rounds, "alpha", "testmap", _CALLOUTS["testmap"])

    assert utility is not None and utility["name"] == "A Main" and utility["cells"] == [[0, 0, 1]]
    assert attack is not None and attack["name"] == "Site A light at 0:40" and attack["site"] == "A"
    assert attack is not None and attack["cells"] == [[0, 0, 1]]
    assert habit is not None and habit["name"] == "Alpha Player holds A at 0:15"
    assert habit is not None and habit["cells"] == [[0, 0, 1]]
    assert operator["0_20"]["name"] == "Operator holder positions"
    assert operator["0_20"]["cells"] == [[0, 0, 1]]
    assert operator["20_40"]["cells"] == [[63, 63, 1]]
    assert _item_layer({"kind": "weak_spot"}, rounds, _ZONES, _CALLOUTS["testmap"], "alpha", "testmap") is None


def test_operator_layers_fall_back_to_t10_when_t15_is_missing() -> None:
    row = {
        "map": "testmap",
        "players": {
            "p1": {"team_id": "alpha", "side": "defender", "has_operator": True},
        },
        "samples": {"t10": {"p1": [100, 100]}, "t15": {}, "t30": {"p1": [10_000, 10_000]}},
        "deaths": {},
    }

    operator = _operator_layers([row], "alpha", "testmap", _CALLOUTS["testmap"])

    assert operator["0_20"]["cells"] == [[0, 0, 1]]
    assert operator["20_40"]["cells"] == [[63, 63, 1]]


def test_neutral_recommendation_summary_appears_only_without_a_validated_pass() -> None:
    assert _recommendation_summary("Cloud9", []) == "Cloud9 look like the league here."
    assert _recommendation_summary("Cloud9", [{"passes": True, "validated": True}]) == ""
    assert _recommendation_summary(
        "Cloud9",
        [{"passes": True, "validated": True, "team_specific": False, "descriptive": True}],
    ) == "Cloud9 look like the league here."


def test_export_data_writes_group_validation_and_team_map_aggregates(tmp_path: Path) -> None:
    rounds, zones, callouts, metrics, candidates = _export_inputs()
    result = export_data(
        rounds,
        zones,
        callouts,
        metrics,
        candidates,
        {"fake-series": "vct"},
        {
            "fake-series": {
                "event": "VCT Fake Event",
                "date": "2026-01-01",
                "scheduled_start": "2026-01-01T00:00:00Z",
            }
        },
        tmp_path,
        generated_at="2026-01-01T00:00:00Z",
    )

    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    alpha = json.loads((tmp_path / "teams" / "alpha" / "testmap.json").read_text(encoding="utf-8"))
    bravo = json.loads((tmp_path / "teams" / "bravo" / "testmap.json").read_text(encoding="utf-8"))
    assert result["files"] == 4
    assert result["total_kb"] == 12.494
    assert result["teams"] == 2 and result["maps"] == 1
    assert result["vct_use_today_0"] == 2
    assert result["gc_use_today_0"] == 0
    assert result["vct_coverage_all_team_maps"] == 2
    assert result["vct_coverage_all_on_map_validated"] == 0
    assert result["vct_coverage_cloud9_opponents_team_maps"] == 0
    assert result["gc_coverage_all_team_maps"] == 0
    assert [item["team"] for item in index["groups"]["vct"]] == ["Alpha", "Bravo"]
    assert index["validation"]["vct"]["a40"]["n"] == 8
    assert index["use_today_features"] == {"vct": [], "gc": []}
    assert index["validation"]["vct"]["use_today_features"] == []
    assert index["validation"]["vct"]["not_built"] == ["First-duel location", "Next-round buy", "Retake timing"]
    assert index["event_coverage"]["vct"] == {
        "events": ["VCT Fake Event"],
        "data_period": {"start": "2026-01-01", "end": "2026-01-01"},
    }
    assert alpha["def_rounds"] == 4 and bravo["def_rounds"] == 4
    assert alpha["data_period"] == {"start": "2026-01-01", "end": "2026-01-01"}
    assert all(card["player"].startswith("Alpha") for card in alpha["players"])
    assert all(card["window"] in {"t15", "t30"} for card in alpha["players"])
    assert all("vs_league_pp" in card and "held_k" in card and "held_n" in card for card in alpha["players"])
    assert alpha["habits"] and alpha["operator"]["holder"] == "Alpha Player 0"
    assert alpha["self_scout"] is False
    assert alpha["today"] and alpha["today"][0]["kind"] == "notice"
    assert all(item["k"] >= 0 and f"{item['k']}/{item['n']}" in item["line"] for item in alpha["attack_plan"])
    assert all(card["player"].startswith("Bravo") for card in bravo["players"])


def test_data_period_uses_only_scheduled_starts_of_contributing_series() -> None:
    rows = [
        {"series_id": "earlier", "map": "testmap"},
        {"series_id": "later", "map": "testmap"},
        {"series_id": "missing-date", "map": "testmap"},
    ]
    series_info = {
        "earlier": {"scheduled_start": "2025-01-16T22:00:00-05:00"},
        "later": {"scheduled_start": "2025-08-31T12:00:00Z"},
        "missing-date": {"date": "2026-09-02"},
        "unused": {"scheduled_start": "2024-01-01T00:00:00Z"},
    }

    assert _data_period(rows, series_info) == {"start": "2025-01-17", "end": "2025-08-31"}


def test_event_coverage_includes_events_with_group_rounds_in_chronological_order() -> None:
    rows = [
        {"series_id": "late"},
        {"series_id": "early"},
        {"series_id": "no-event"},
    ]
    series_info = {
        "late": {"event": "VCT Stage 2", "scheduled_start": "2025-08-31T00:00:00Z"},
        "early": {"event": "VCT Kickoff", "scheduled_start": "2025-01-16T00:00:00Z"},
        "no-event": {"scheduled_start": "2025-03-01T00:00:00Z"},
        "unused": {"event": "Unused event", "scheduled_start": "2024-01-01T00:00:00Z"},
    }

    assert _event_coverage(rows, series_info) == {
        "events": ["VCT Kickoff", "VCT Stage 2"],
        "data_period": {"start": "2025-01-16", "end": "2025-08-31"},
    }


def test_self_scout_copy_uses_second_person_for_each_card_kind() -> None:
    utility_headline, utility_plan = _self_scout_copy(
        {"kind": "utility", "ability": "turret", "spot": "A Main", "k": 4, "n": 8, "league_rate": 0.5}
    )
    attack_headline, attack_plan = _self_scout_copy(
        {"kind": "attack_plan", "site": "B", "k": 4, "n": 8, "league_rate": 0.5}
    )
    weak_headline, weak_plan = _self_scout_copy(
        {"kind": "weak_spot", "title": "lost opening duel", "k": 2, "n": 8, "league_rate": 0.5}
    )

    assert utility_headline.startswith("Your ") and "opponents can plan" in utility_headline
    assert utility_plan.startswith("Consider varying")
    assert attack_headline.startswith("Your lighter site") and attack_plan.startswith("Review these rounds")
    assert weak_headline.startswith("You won 2/8 rounds") and weak_plan.startswith("Review these rounds")
    common_headline, common_plan = _self_scout_copy(
        {"team_specific": False, "k": 2, "n": 8, "league_rate": 0.5}
    )
    assert "2/8" in common_headline and "league 50%" in common_headline
    assert "common in the league" in common_headline
    assert "not a team-specific tell" in common_plan


def test_coverage_stats_count_team_maps_and_each_fill_source() -> None:
    team_maps = {
        ("vct", "Alpha", "ascent"),
        ("vct", "Bravo", "lotus"),
    }
    scopes = {
        ("vct", "Alpha", "ascent"): {"on_map", "other_map"},
        ("vct", "Bravo", "lotus"): {"all_maps", "descriptive"},
    }

    result = _coverage_stats(scopes, team_maps)

    assert result == {
        "team_maps": 2,
        "on_map_validated": 1,
        "on_map_share": 0.5,
        "all_maps_needed": 1,
        "other_map_needed": 1,
        "descriptive_needed": 1,
    }


def test_descriptive_on_map_item_is_not_counted_as_validated_coverage() -> None:
    assert _today_scopes(
        [
            {"scope": "on_map", "descriptive": True},
            {"scope": "all_maps"},
            {"scope": "other_map"},
        ]
    ) == {"descriptive", "all_maps", "other_map"}


def test_placebo_flag_is_limited_to_validated_model_features(tmp_path: Path) -> None:
    rounds, zones, callouts, metrics, candidates = _export_inputs()
    for row in rounds:
        defending = next(
            player["team_name"]
            for player in row["players"].values()
            if player["side"] == "defender"
        )
        if row["first_kill"]["killer_side"] == "attacker":
            row["winner_side"] = "attacker" if defending == "Alpha" else "defender"
        if defending == "Alpha":
            row["casts"] = [
                {"player": "alpha_player_1", "ability": "turret", "t": 3, "x": 100, "y": 100}
            ]
    validation = {
        "vct": {
            "passed": ["a40", "c", "f"],
            "use_today_features": [],
            "features": {
                feature: {"team_specific": False}
                for feature in ("a40", "c", "f")
            },
        },
        "gc": {"passed": [], "features": {}},
    }
    validation["vct"]["features"]["c"]["team_specific_check"] = {
        "real_edge": 0.1,
        "other_team_edge": -0.02,
        "difference": 0.12,
        "difference_interval": [0.04, 0.2],
    }

    export_data(
        rounds,
        zones,
        callouts,
        metrics,
        candidates,
        {"fake-series": "vct"},
        {"fake-series": {"event": "VCT Fake Event", "date": "2026-01-01"}},
        tmp_path,
        validation_data=validation,
    )

    alpha = json.loads((tmp_path / "teams" / "alpha" / "testmap.json").read_text(encoding="utf-8"))
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert alpha["attack_plan"]
    assert all(item["team_specific"] is False for item in alpha["attack_plan"])
    assert all(item["descriptive"] is True for item in alpha["attack_plan"])
    assert all(item["note"] == "Also common in the league" for item in alpha["attack_plan"])
    assert alpha["utility"]
    assert all(item["descriptive"] is True for item in alpha["utility"])
    assert all(item["note"] == "Also common in the league" for item in alpha["utility"])
    assert alpha["weak_spots"]
    assert all(item["descriptive"] is True for item in alpha["weak_spots"])
    assert all(item["note"] == "Also common in the league" for item in alpha["weak_spots"])
    assert index["validation"]["vct"]["use_today_features"] == []
    assert index["use_today_features"]["vct"] == []
    assert index["data_period"] == {"start": "2026-01-01", "end": "2026-01-01"}
    assert index["validation"]["vct"]["features"]["c"]["team_specific_check"]["difference"] == 0.12
    assert all("team_specific" not in item for item in alpha["habit_items"])


def test_cloud9_default_and_opponents_use_scheduled_series_order(tmp_path: Path) -> None:
    rounds, zones, callouts, metrics, candidates = _export_inputs()
    for row in rounds:
        series_id = "old-series" if row["game_index"] == 0 else "latest-series"
        row["series_id"] = series_id
        row["scheduled_start"] = (
            "2026-01-01T00:00:00Z" if series_id == "old-series" else "2026-02-01T00:00:00Z"
        )
        for player in row["players"].values():
            if player["team_name"] == "Alpha":
                player["team_id"] = "cloud9"
                player["team_name"] = "Cloud9"
            else:
                player["team_id"] = "opponent"
                player["team_name"] = "Opponent"
    latest_extra = [_round(1, number, "Alpha" if number % 2 else "Bravo") for number in range(1, 7)]
    for row in latest_extra:
        row["series_id"] = "latest-series"
        row["scheduled_start"] = "2026-02-01T00:00:00Z"
        row["map"] = "secondmap"
        for player in row["players"].values():
            if player["team_name"] == "Alpha":
                player["team_id"] = "cloud9"
                player["team_name"] = "Cloud9"
            else:
                player["team_id"] = "opponent"
                player["team_name"] = "Opponent"
    zones = {**zones, "secondmap": zones["testmap"]}
    callouts = {**callouts, "secondmap": callouts["testmap"]}

    export_data(
        rounds + latest_extra,
        zones,
        callouts,
        metrics,
        candidates,
        {"old-series": "vct", "latest-series": "vct"},
        {
            "old-series": {
                "event": "VCT Americas Old Event",
                "scheduled_start": "2026-01-01T00:00:00Z",
            },
            "latest-series": {
                "event": "VCT Americas Latest Event",
                "scheduled_start": "2026-02-01T00:00:00Z",
            },
        },
        tmp_path,
        team_metadata_names={"cloud9": "Cloud9", "opponent": "Opponent"},
    )

    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    opponent = json.loads((tmp_path / "teams" / "opponent" / "secondmap.json").read_text(encoding="utf-8"))

    assert index["default"] == {"team": "opponent", "map": "secondmap"}
    assert index["cloud9_opponents"] == ["opponent"]
    assert opponent["self_scout"] is False


def test_export_prunes_stale_teams_and_maps_without_touching_outside_output(tmp_path: Path) -> None:
    rounds, zones, callouts, metrics, candidates = _export_inputs()
    second_map = "secondmap"
    initial_rounds = rounds + [{**round_data, "map": second_map} for round_data in rounds]
    export_zones = {**zones, second_map: zones["testmap"]}
    export_callouts = {**callouts, second_map: callouts["testmap"]}
    output_directory = tmp_path / "public-data"
    outside_directory = tmp_path / "outside"
    outside_directory.mkdir()
    outside_marker = outside_directory / "keep.txt"
    outside_marker.write_text("untouched", encoding="utf-8")

    export_data(
        initial_rounds,
        export_zones,
        export_callouts,
        metrics,
        candidates,
        {"fake-series": "vct"},
        {"fake-series": {"event": "VCT Fake Event", "date": "2026-01-01"}},
        output_directory,
    )
    (output_directory / "teams" / "outside-team").symlink_to(outside_directory, target_is_directory=True)

    renamed_rounds = []
    for round_data in rounds:
        defenders = [
            player for player in round_data["players"].values() if player["side"] == "defender"
        ]
        if not any(player["team_name"] == "Alpha" for player in defenders):
            continue
        renamed_round = copy.deepcopy(round_data)
        for player in renamed_round["players"].values():
            if player["team_name"] == "Alpha":
                player["team_name"] = "Renamed Alpha"
        renamed_rounds.append(renamed_round)

    export_data(
        renamed_rounds,
        export_zones,
        export_callouts,
        metrics,
        candidates,
        {"fake-series": "vct"},
        {"fake-series": {"event": "VCT Fake Event", "date": "2026-01-01"}},
        output_directory,
    )

    team_directories = {path.name for path in (output_directory / "teams").iterdir()}
    assert team_directories == {"renamed-alpha"}
    assert (output_directory / "teams" / "renamed-alpha" / "testmap.json").is_file()
    assert {path.name for path in (output_directory / "maps").glob("*.json")} == {"testmap.json"}
    assert outside_marker.read_text(encoding="utf-8") == "untouched"


def test_export_job_runs_through_safe_runner_with_only_allowlisted_summaries(tmp_path: Path) -> None:
    rounds, zones, _callouts, metrics, candidates = _export_inputs()
    work = tmp_path / "work"
    rounds_directory = work / "rounds"
    insights_directory = work / "insights"
    data_directory = tmp_path / "grid"
    (data_directory / "val").mkdir(parents=True)
    rounds_directory.mkdir(parents=True)
    insights_directory.mkdir()
    (rounds_directory / "fake.json").write_text(json.dumps(rounds), encoding="utf-8")
    (work / "zones.json").write_text(json.dumps(zones), encoding="utf-8")
    grid_callouts = {
        "data": [
            {
                "displayName": "Testmap",
                "callouts": [
                    {"regionName": "A Main", "superRegionName": "A", "location": {"x": 0, "y": 0}},
                    {"regionName": "B Main", "superRegionName": "B", "location": {"x": 10_000, "y": 10_000}},
                ],
                "xMultiplier": 0.0001,
                "yMultiplier": 0.0001,
                "xScalarToAdd": 0,
                "yScalarToAdd": 0,
            }
        ]
    }
    (work / "callouts.json").write_text(json.dumps(grid_callouts), encoding="utf-8")
    (work / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    (insights_directory / "candidates.json").write_text(json.dumps(candidates), encoding="utf-8")
    (data_directory / "val" / "series.csv").write_text(
        "series_id,event,scheduled_start\nfake-series,VCT Fake Event,2026-01-01\n",
        encoding="utf-8",
    )
    (insights_directory / "validation.json").write_text(
        json.dumps(
            {
                "vct": {
                    "features": {},
                    "passed": ["a40", "c", "f"],
                    "measured": 8,
                    "not_built": ["First-duel location", "Next-round buy", "Retake timing"],
                    "habits_strong": {"passed": True},
                },
                "gc": {
                    "features": {},
                    "passed": [],
                    "measured": 8,
                    "not_built": ["First-duel location", "Next-round buy", "Retake timing"],
                    "habits_strong": {"passed": False},
                },
            }
        ),
        encoding="utf-8",
    )
    teams_directory = data_directory / "meta"
    teams_directory.mkdir(parents=True)
    (teams_directory / "teams.csv").write_text(
        "title,team_id,name,other_names\nAlpha,Alpha,Alpha,\nBravo,Bravo,Bravo,\n",
        encoding="utf-8",
    )
    output_directory = tmp_path / "public-data"
    log_directory = tmp_path / "safe-logs"
    environment = os.environ.copy()
    environment.update(
        {
            "C9_WORK_DIR": str(work),
            "STL_DATA_DIR": str(data_directory),
            "C9_EXPORT_DIR": str(output_directory),
            "C9_LOG_DIR": str(log_directory),
        }
    )

    result = subprocess.run(
        [str(_ROOT / ".venv" / "bin" / "python"), "tools/safe_run.py", "pipeline.jobs.export_job"],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    expected_reports = {
        "all.export.files",
        "all.export.total_kb",
        "all.export.teams",
        "all.export.maps",
        "all.vct.use_today_0",
        "all.vct.use_today_1",
        "all.vct.use_today_2",
        "all.vct.use_today_3",
        "all.gc.use_today_0",
        "all.gc.use_today_1",
        "all.gc.use_today_2",
        "all.gc.use_today_3",
    }
    expected_reports |= {
        f"all.{group}.coverage.{subset}.{metric}"
        for group in ("vct", "gc")
        for subset in ("all", "cloud9_opponents")
        for metric in (
            "team_maps",
            "on_map_validated",
            "on_map_share",
            "all_maps_needed",
            "other_map_needed",
            "descriptive_needed",
        )
    }
    assert len(lines) == 36
    assert {line.split("\t")[1] for line in lines} == expected_reports
    assert (output_directory / "index.json").is_file()
    alpha = json.loads((output_directory / "teams" / "alpha" / "testmap.json").read_text(encoding="utf-8"))
    watch_rows = [
        round_row
        for section in ("today", "attack_plan", "utility", "weak_spots")
        for item in alpha[section]
        for round_row in item["watch"]
    ]
    assert watch_rows
    assert all(row["date"] == "2026-01-01" for row in watch_rows)


def test_fake_export_tool_is_deterministic(tmp_path: Path) -> None:
    output = tmp_path / "fake-output"
    command = [str(_ROOT / ".venv" / "bin" / "python"), str(_ROOT / "tools" / "make_fake_export.py"), "--output", str(output)]
    first = subprocess.run(command, cwd=_ROOT, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    first_files = {path.relative_to(output): path.read_bytes() for path in output.rglob("*.json")}
    watch_rows = [
        round_row
        for path in output.glob("teams/*/*.json")
        for section in ("today", "attack_plan", "utility", "weak_spots")
        for item in json.loads(path.read_text(encoding="utf-8"))[section]
        for round_row in item["watch"]
    ]
    assert watch_rows
    assert all(row["date"] for row in watch_rows)
    second = subprocess.run(command, cwd=_ROOT, capture_output=True, text=True, check=False)
    assert second.returncode == 0, second.stderr
    second_files = {path.relative_to(output): path.read_bytes() for path in output.rglob("*.json")}
    assert first_files
    assert first_files == second_files


def test_readme_data_and_riot_notices_and_code_license_are_present() -> None:
    readme = (_ROOT / "README.md").read_text(encoding="utf-8")
    license_text = (_ROOT / "LICENSE").read_text(encoding="utf-8")
    riot_notice = (
        "This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. "
        "Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc."
    )
    assert "## Data and notices" in readme
    assert "official GRID esports data" in readme and "shown only as aggregates" in readme
    assert "Raw data is not included in this repository or the app" in readme
    assert "STL_DATA_DIR" in readme and "valorant-api.com" in readme
    assert "The MIT License in `LICENSE` covers this code only, not GRID data." in readme
    assert riot_notice in readme
    assert "Copyright (c) 2026 the project contributors" in license_text