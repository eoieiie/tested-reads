"""Tests for safe, deterministic static aggregate exports."""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from pipeline.extract import extract_series

from pipeline.export import (
    ExportError,
    _choose_default_team_map,
    _cloud9_series_opponents,
    _item_layer,
    _map_layer,
    _operator_layers,
    _self_scout_copy,
    _coverage_stats,
    _data_period,
    _without_match_totals,
    _event_coverage,
    _public_recommendation,
    _recommendation_window,
    _spot_marker,
    _today_scopes,
    _utility_headline,
    _watch_context,
    assign_slugs,
    export_data,
    map_document,
    slugify,
    validate_files,
)
from pipeline.recommend import stands_out
from tools.make_fake_series import make_fake_series

_ROOT = Path(__file__).resolve().parents[1]


def test_watch_context_uses_only_safe_opponent_names(tmp_path: Path) -> None:
    """Resolve opposing IDs through the public name mapping, never as a fallback."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1)
    row = extract_series(source)[0]
    result = _watch_context(row, "fake-t1", {"fake-t1": "Fake Alpha", "fake-t2": "Fake Bravo"})
    assert result["watch_opponent"] == "Fake Bravo"
    assert _watch_context(row, "fake-t1", {"fake-t2": "fake-t2"})["watch_opponent"] == "Unknown opponent"
    assert _watch_context(row, "fake-t1", {})["watch_opponent"] == "Unknown opponent"


@pytest.mark.parametrize(
    ("maps", "expected"),
    [
        (
            [
                ("alpha", 25, 13, [{"scope": "on_map"}, {"scope": "other_map"}, {"scope": "other_map"}]),
                ("bravo", 20, 10, [{"scope": "on_map"}, {}]),
            ],
            "bravo",
        ),
        ([("alpha", 20, 12, [{}]), ("bravo", 25, 10, [{"n": 1}])], "bravo"),
        ([("bravo", 20, 10, [{}]), ("alpha", 20, 10, [{}])], "alpha"),
        ([("alpha", 25, 10, [{"scope": "other_map"}]), ("bravo", 20, 12, [])], "alpha"),
        ([("bravo", 25, 10, []), ("alpha", 20, 10, [])], "alpha"),
        ([], None),
    ],
)
def test_choose_default_map(maps: list[tuple[str, int, int, list[dict]]], expected: str | None) -> None:
    """Rank exported on-map reads, counted uses, and map names."""
    candidates = [("Team", "team", name, rounds, today) for name, rounds, _, today in maps]
    selected = _choose_default_team_map(candidates)
    assert (selected["map"] if selected else None) == expected


def test_choose_default_team_map_ranks_opponents_by_on_map_cards_rounds_and_name() -> None:
    """Count only on-map cards, then use team/map names for ties."""
    cards = [{"scope": "on_map"}] * 3
    candidates = [
        ("Zulu", "zulu", "ascent", 200, cards[:2] + [{"scope": "other_map"}]),
        ("Bravo", "bravo", "haven", 80, cards),
        ("Alpha", "alpha", "lotus", 80, cards),
        ("Alpha", "alpha", "haven", 80, cards),
        ("Charlie", "charlie", "lotus", 79, cards),
    ]
    assert _choose_default_team_map(candidates) == {"team": "alpha", "map": "haven"}
    assert _choose_default_team_map([]) is None
    assert _choose_default_team_map([("Zulu", "zulu", "ascent", 100, []), ("Alpha", "alpha", "haven", 50, [])]) == {"team": "alpha", "map": "haven"}


def test_choose_default_team_map_prefers_distinct_on_map_players() -> None:
    """Player variety breaks card-count and use-count ties, ignoring other maps."""
    same = [{"scope": "on_map", "player": "One"}] * 3
    varied = [{"scope": "on_map", "player": name} for name in ("One", "Two", "Three")]
    candidates = [
        ("Alpha", "alpha", "haven", 100, same),
        ("Bravo", "bravo", "haven", 20, varied),
        ("Charlie", "charlie", "haven", 200, same[:2] + [{"scope": "other_map", "player": "Four"}]),
    ]
    assert _choose_default_team_map(candidates) == {"team": "bravo", "map": "haven"}
    assert _choose_default_team_map([candidates[0], candidates[2]]) == {"team": "alpha", "map": "haven"}
    missing = [{"scope": "on_map"}, {"scope": "on_map", "player": None}, {"scope": "on_map", "player": ""}]
    assert _choose_default_team_map([("Zulu", "zulu", "haven", 200, missing), candidates[0]]) == {"team": "alpha", "map": "haven"}


def test_choose_default_team_map_prioritizes_counted_uses_then_players_then_names() -> None:
    """Use on-map card count, summed n, player variety, and names in that order."""
    more_players = [{"scope": "on_map", "player": name, "n": 10} for name in ("One", "Two", "Three")]
    more_uses = [{"scope": "on_map", "player": "One", "n": 20}] * 3
    fewer_cards = more_uses[:2] + [{"scope": "other_map", "player": "Four", "n": 1000}]
    candidates = [
        ("Alpha", "alpha", "haven", 500, more_players),
        ("Bravo", "bravo", "haven", 1, more_uses),
        ("Charlie", "charlie", "haven", 1000, fewer_cards),
    ]
    assert _choose_default_team_map(candidates) == {"team": "bravo", "map": "haven"}
    tied_uses = [{**card, "n": 20} for card in more_players]
    assert _choose_default_team_map([candidates[1], ("Zulu", "zulu", "haven", 1, tied_uses)]) == {"team": "zulu", "map": "haven"}
    assert _choose_default_team_map([("Zulu", "zulu", "haven", 500, tied_uses), ("Alpha", "alpha", "lotus", 1, tied_uses)]) == {"team": "alpha", "map": "lotus"}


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
                "team_id": team.lower(),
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
    assert validate_files({"ok.json": b'{"k":2,"n":4,"line":"2 of the 4 rounds."}'}) > 0
    with pytest.raises(ExportError, match="omits k/n"):
        validate_files({"bad.json": b'{"k":2,"n":4,"line":"12 of the 4 rounds."}'})
    assert validate_files({"aggregate.json": b'{"rate":0.123456}'}) > 0


def test_export_safety_rejects_standalone_long_numbers_in_public_text() -> None:
    for field in ("headline", "stat", "detail", "plan", "action", "line", "note", "summary", "summaries"):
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


def test_removed_status_copy_is_absent_from_public_data_and_readme() -> None:
    forbidden = re.compile(
        r"Descriptive|Also common|look like the league|not validated|Not passed|Not built|placebo|Not enough rounds",
        re.IGNORECASE,
    )
    data_directory = _ROOT / "web" / "public" / "data"
    public_files = sorted(path for path in data_directory.rglob("*") if path.is_file())
    assert public_files
    contents = [(path, path.read_text(encoding="utf-8")) for path in public_files]
    contents.append((_ROOT / "README.md", (_ROOT / "README.md").read_text(encoding="utf-8")))

    matches = [f"{path.relative_to(_ROOT)}: {forbidden.search(text).group(0)}" for path, text in contents if forbidden.search(text)]

    assert matches == []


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
    assert attack is not None and attack["name"] == "Site A light 40 s after barriers drop" and attack["site"] == "A"
    assert attack is not None and attack["cells"] == [[0, 0, 1]]
    assert habit is not None and habit["name"] == "Alpha Player holds A 15 s after barriers drop"
    assert habit is not None and habit["cells"] == [[0, 0, 1]]
    attack_row = {**row, "players": {"p1": {**player, "side": "attacker"}}}
    habit_both_sides = _item_layer(
        {"kind": "habit", "player": "Alpha Player", "agent": "jett", "zone": "A"},
        [row, attack_row], _ZONES, _CALLOUTS["testmap"], "alpha", "testmap",
    )
    assert habit_both_sides is not None and habit_both_sides["cells"] == [[0, 0, 1]]
    assert operator["0_20"]["name"] == "Operator holder positions"
    assert operator["0_20"]["cells"] == [[0, 0, 1]]
    assert operator["20_40"]["cells"] == [[63, 63, 1]]
    assert _item_layer({"kind": "weak_spot"}, rounds, _ZONES, _CALLOUTS["testmap"], "alpha", "testmap") is None


def test_new_candidate_layers_filter_side_pistol_buy_class_and_postplant_sample() -> None:
    attack = _round(0, 1, "Bravo")
    attack["plant"] = [100, 100]
    attack_layer = _item_layer(
        {"kind": "pistol_attack", "site": "A"},
        [attack],
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )
    defense = _round(0, 1, "Alpha")
    defense["samples"]["t20"] = {"alpha_player_0": [100, 100]}
    defense_layer = _item_layer(
        {"kind": "pistol_defence", "site": "A"},
        [defense],
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )
    defense["round_number"] = 2
    nonpistol_layer = _item_layer(
        {"kind": "pistol_defence", "site": "A"},
        [defense],
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )
    buy_layer = _item_layer(
        {"kind": "buy_site", "site": "A", "buy_class": "full"},
        [attack],
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )
    postplant = _round(0, 2, "Bravo")
    postplant["plant"] = [100, 100]
    postplant["plant_t"] = 25
    postplant["samples"]["p10"] = {"alpha_player_0": [100, 100]}
    postplant_layer = _item_layer(
        {
            "kind": "postplant",
            "player": "Alpha Player 0",
            "agent": "jett",
            "site": "A",
            "spot": "A Main",
        },
        [postplant],
        _ZONES,
        _CALLOUTS["testmap"],
        "alpha",
        "testmap",
    )

    assert attack_layer is not None and attack_layer["site"] == "A"
    assert attack_layer["cells"] == [[0, 0, 1]]
    assert defense_layer is not None and defense_layer["cells"] == [[0, 0, 1]]
    assert nonpistol_layer is not None and nonpistol_layer["cells"] == []
    assert buy_layer is not None and buy_layer["cells"] == [[0, 0, 1]]
    assert postplant_layer is not None and postplant_layer["spot"] == {
        "u": 0.0,
        "v": 0.0,
        "name": "A Main",
    }
    assert postplant_layer["cells"] == [[0, 0, 1]]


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


def test_public_recommendation_exports_standouts_without_validation_metadata() -> None:
    item = {
        "feature": "c", "kind": "utility", "title": "Utility", "k": 80, "n": 100,
        "league_rate": 0.4, "league_n": 100, "validated": True, "passes": False,
        "baseline": "available", "descriptive": True, "team_specific": False,
        "matches_seen": 2, "matches_total": 3,
        "note": "private note", "detail": "measured detail",
        "attack_plan_t20_note": "private attack detail", "utility_summary": "private summary",
        "watch": [{"note": "private round note", "round_number": 12}],
        "validation": {"passed": ["c"]}, "placebo": {"rate": 0.3},
        "measured": 14, "not_built": ["a feature"], "passed": ["c"],
    }

    public_item = _public_recommendation(item)

    assert public_item is not None
    assert public_item["detail"] == "measured detail"
    assert public_item["matches_seen"] == 2
    assert "matches_total" not in public_item
    assert not {"descriptive", "team_specific", "note", "passes", "validated", "baseline"} & public_item.keys()
    assert public_item["watch"] == [{"round_number": 12}]
    assert "attack_plan_t20_note" not in public_item
    assert "utility_summary" not in public_item
    assert "validation" not in public_item and "placebo" not in public_item
    assert "measured" not in public_item and "not_built" not in public_item and "passed" not in public_item
    assert stands_out(public_item)
    assert _public_recommendation({**item, "k": 50, "league_rate": 0.5}) is None
    assert _public_recommendation({**item, "n": 7}) is None
    assert _public_recommendation({**item, "validated": False}) is None
    assert _public_recommendation({**item, "baseline": "insufficient"}) is None


@pytest.mark.parametrize(("ability", "effect"), [("zero-point", "suppression"), ("prowler", "nearsight")])
def test_public_recommendation_names_the_effect_of_abilities_that_do_not_reveal(ability: str, effect: str) -> None:
    """ZERO/POINT suppresses and Prowler nearsights, so a card must not tell players to wait for a reveal."""
    item = {
        "feature": "c", "kind": "utility", "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100,
        "title": "Utility", "ability": ability, "action": "Hold the first peek until the reveal ends.",
        "plan": "On pistol rounds, if Fade (Fake Player) casts it from B Main early, hold the first peek until the reveal ends.",
    }

    public_item = _public_recommendation(item)

    assert public_item is not None
    assert "reveal" not in public_item["plan"] + public_item["action"]
    assert public_item["action"].endswith(f"{effect} ends.") and public_item["action"][0].isupper()
    assert public_item["plan"] == (
        "On pistol rounds, if Fade (Fake Player) casts it from B Main early, "
        + public_item["action"][0].lower() + public_item["action"][1:]
    )
    recon = _public_recommendation({**item, "ability": "recon-bolt"})
    assert recon is not None and (recon["plan"], recon["action"]) == (item["plan"], item["action"])


def test_self_scout_copy_calls_only_scouting_abilities_a_scan() -> None:
    """A Cloud9 card asks for a new scan timing only when the ability scans."""
    item = {"kind": "utility", "agent": "kayo", "map": "abyss", "spot": "A Main", "k": 8, "n": 10, "league_rate": 0.1}
    assert "scan" in _self_scout_copy({**item, "ability": "recon-bolt"})[1]
    for ability in ("zero-point", "prowler"):
        assert "scan" not in _self_scout_copy({**item, "ability": ability})[1]


def test_committed_cards_mention_a_reveal_only_for_abilities_that_reveal() -> None:
    """Keep the shipped card text in step with the wording rule."""
    wrong = [
        f"{path.parent.name}/{path.stem} {item['ability']}"
        for path in sorted((_ROOT / "web/public/data/teams").glob("*/*.json"))
        for section in ("today", "utility")
        for item in json.loads(path.read_text(encoding="utf-8")).get(section, [])
        if item.get("ability") in {"zero-point", "prowler"}
        and re.search(r"reveal|scan timing", " ".join(str(item.get(key, "")) for key in ("plan", "action", "self_plan")))
    ]
    assert wrong == []


def test_public_recommendation_describes_the_light_site_as_counted() -> None:
    """A tie counts for the earlier letter, and a site light in under half the rounds is not called their lighter site."""
    line = "On Fake, site {} had the fewest defenders 40 s after barriers drop in {} of the {} defence rounds with position samples (league 20%)."
    base = {"feature": "a40", "kind": "attack_plan", "league_rate": 0.2, "league_n": 100, "title": "Thin site"}

    def public(site: str, k: int, n: int) -> dict[str, object]:
        """Return the public card for a fake light site."""
        item = _public_recommendation({
            **base, "site": site, "k": k, "n": n, "line": line.format(site, k, n), "detail": line.format(site, k, n),
            "plan": f"On a late hit, site {site} has been their lighter site 40 s after barriers drop.",
        })
        assert item is not None
        return item

    often, rare = public("A", 74, 85), public("B", 40, 100)
    assert often["plan"] == "On a late hit, site A has been their lighter site 40 s after barriers drop."
    assert "site A had the fewest defenders, alone or tied, 40 s after" in str(often["detail"]) and often["line"] == often["detail"]
    assert rare["plan"] == "On a late hit, look at site B: 40 s after barriers drop they left it lightest more often than the league does."
    assert rare["detail"] == line.format("B", 40, 100)


def test_committed_light_site_cards_follow_the_wording_rule() -> None:
    """Keep the shipped light-site cards in step with the wording rule."""
    cards = [
        item
        for path in sorted((_ROOT / "web/public/data/teams").glob("*/*.json"))
        for section in ("today", "attack_plan")
        for item in json.loads(path.read_text(encoding="utf-8")).get(section, [])
        if item.get("kind") == "attack_plan"
    ]
    assert cards
    for item in cards:
        assert ("has been their lighter site" in item["plan"]) == (2 * item["k"] > item["n"])
        assert ("alone or tied" in item["detail"]) == (item["site"] == "A")


def test_public_recommendation_exports_time_window_only_for_timed_headlines() -> None:
    base = {
        "feature": "c", "kind": "utility", "k": 80, "n": 100,
        "league_rate": 0.4, "league_n": 100,
    }

    assert _recommendation_window({**base, "headline": "Recon by 0:20"}) == "0-20"
    assert _recommendation_window({**base, "title": "Utility set at 0:15"}) == "0-20"
    assert _recommendation_window({**base, "headline": "Thin site at 0:40"}) == "20-40"
    assert _recommendation_window({**base, "headline": "Untimed headline", "title": "Utility by 0:20"}) == "0-20"
    assert _recommendation_window({**base, "headline": "Untimed read"}) is None
    assert _recommendation_window({**base, "headline": "After 0:45"}) is None
    assert _public_recommendation({**base, "title": "Recon by 0:20"})["window"] == "0-20"
    assert "window" not in _public_recommendation({**base, "title": "Untimed read"})


def test_public_json_removes_match_denominators_recursively() -> None:
    document = {
        "matches_total": 4,
        "today": [{"matches_seen": 2, "matches_total": 3}],
        "nested": {"Matches_Total": 8, "kept": "aggregate"},
    }

    assert _without_match_totals(document) == {
        "today": [{"matches_seen": 2}],
        "nested": {"kept": "aggregate"},
    }


def test_utility_headline_copies_validation_measurements() -> None:
    validation = {
        "features": {
            "c": {
                "model_rate": 0.72,
                "baseline_rate": 0.51,
                "difference_interval": [0.08, 0.31],
                "n": 74,
            }
        }
    }

    assert _utility_headline(validation) == {
        "model_rate": 0.72,
        "league_rate": 0.51,
        "difference": 0.21,
        "difference_interval": [0.08, 0.31],
        "n": 74,
    }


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
    assert result["files"] == 8
    assert index["players"] == {"vct": "players/cloud9.json", "gc": "players/cloud9-gc.json"}
    assert result["total_kb"] > 0
    assert result["teams"] == 2 and result["maps"] == 1
    assert result["vct_use_today_0"] == 2
    assert result["gc_use_today_0"] == 0
    assert result["vct_coverage_all_team_maps"] == 2
    assert result["vct_coverage_all_use_today_0"] == 2
    assert result["vct_coverage_all_hidden_tab_attack_plan"] == 2
    assert result["vct_coverage_cloud9_opponents_team_maps"] == 0
    assert result["gc_coverage_all_team_maps"] == 0
    assert [item["team"] for item in index["groups"]["vct"]] == ["Alpha", "Bravo"]
    assert "validation" not in index and "use_today_features" not in index
    assert index["headline"]["vct"] == {
        "model_rate": 0.6,
        "league_rate": 0.4,
        "difference": 0.2,
        "difference_interval": [0.05, 0.35],
        "n": 8,
    }
    assert index["coverage"]["vct"] == {
        "events": ["VCT Fake Event"],
        "series": 1,
        "rounds": 8,
        "first_match_date": "2026-01-01",
        "last_match_date": "2026-01-01",
    }
    assert alpha["def_rounds"] == 4 and bravo["def_rounds"] == 4
    assert alpha["data_period"] == {"start": "2026-01-01", "end": "2026-01-01"}
    assert all(card["player"].startswith("Alpha") for card in alpha["players"])
    assert all(card["window"] in {"t15", "t30"} for card in alpha["players"])
    assert all("vs_league_pp" in card and "held_k" in card and "held_n" in card for card in alpha["players"])
    assert alpha["habits"] == [] and alpha["operator"]["holder"] == "Alpha Player 0"
    assert alpha["operator"]["note"] == "Holder: player with an Operator at the end of the buy phase."
    assert alpha["self_scout"] is False
    assert alpha["today"] == []
    assert not any("summary" in key or key in {"attack_plan_t20_note", "measured", "not_built", "passed"} for key in alpha)
    assert all(card["n"] >= 8 for card in alpha["players"])
    assert all(item["k"] >= 0 and f"{item['k']}/{item['n']}" in item["line"] for item in alpha["attack_plan"])
    assert all(card["player"].startswith("Bravo") for card in bravo["players"])


def test_export_adds_situations_profiles_and_preserves_existing_fields(tmp_path: Path) -> None:
    rounds, zones, callouts, metrics, candidates = _export_inputs()
    arguments = (rounds, zones, callouts, metrics, candidates, {"fake-series": "vct"}, {}, tmp_path)
    export_data(*arguments, generated_at="2026-01-01T00:00:00Z")
    team_path = tmp_path / "teams" / "alpha" / "testmap.json"
    map_path = tmp_path / "maps" / "testmap.json"
    before_team = json.loads(team_path.read_text(encoding="utf-8"))
    before_map = json.loads(map_path.read_text(encoding="utf-8"))
    before_team.pop("situations")
    before_team.pop("comps")
    before_map.pop("league_situations")
    team_path.write_text(json.dumps(before_team), encoding="utf-8")
    map_path.write_text(json.dumps(before_map), encoding="utf-8")
    result = export_data(*arguments, generated_at="2026-02-01T00:00:00Z", preserve_existing=True)
    team = json.loads(team_path.read_text(encoding="utf-8"))
    map_data = json.loads(map_path.read_text(encoding="utf-8"))
    profile = json.loads((team_path.parent / "profile.json").read_text(encoding="utf-8"))
    assert all(team[key] == value for key, value in before_team.items())
    assert all(map_data[key] == value for key, value in before_map.items())
    assert set(team) - set(before_team) == {"situations", "comps"}
    assert set(map_data) - set(before_map) == {"league_situations"}
    assert map_data["league_situations"]["gc"] is None
    assert set(profile) == {"map_pool", "after_timeout", "league_after_timeout", "veto", "scope"}
    assert result["profiles"] == 2
    assert result["plant_violations"] == 0
    assert result["largest_new_file_bytes"] > 0
    assert result["name_fallback_matches"] >= 2


def test_export_distinguishes_same_named_teams_and_scopes(tmp_path: Path) -> None:
    """Keep same-named teams separate while exposing only aggregate scope."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=2, rounds_per_game=9, maps=("testmap", "othermap"))
    rounds = extract_series(source)
    for row in rounds:
        for player in row["players"].values():
            player["side"] = "defender" if (player["team_id"] == "fake-t1") == (row["round_number"] <= 5) else "attacker"
    zones = {name: _ZONES["testmap"] for name in ("testmap", "othermap")}
    callouts = {name: _CALLOUTS["testmap"] for name in zones}
    metrics = {"vct": {"habits": [], "operator_presets": []}, "gc": {}}
    for identifier, count, label in (("fake-t1", 5, "first"), ("fake-t2", 4, "second")):
        for map_name in zones:
            metrics["vct"]["habits"].append({
                "team": "Shared", "team_id": identifier, "map": map_name, "player": label,
                "agent": "jett", "zone": "A", "k": 10, "n": 10, "league_k": 0, "league_n": 10,
            })
            metrics["vct"]["operator_presets"].append({
                "team": "Shared", "team_id": identifier, "map": map_name,
                "defence_rounds": {"operator_n": count},
                "all_maps": {"defence_rounds": {"operator_n": count * 2}},
            })
    info = {"fake-series-01": {"date": "2026-01-01"}}
    result = export_data(
        rounds, zones, callouts, metrics, {}, {"fake-series-01": "vct"}, info, tmp_path,
        team_metadata_names={"fake-t1": "Shared", "fake-t2": "Shared"},
    )
    index = json.loads((tmp_path / "index.json").read_text())
    entries = index["groups"]["vct"]
    documents = [json.loads((tmp_path / "teams" / entry["slug"] / "testmap.json").read_text()) for entry in entries]
    assert sorted(document["operator"]["defence_rounds"]["operator_n"] for document in documents) == [4, 5]
    assert {document["habits"][0]["player"] for document in documents} == {"first", "second"}
    assert all(document["operator_scope"]["rounds"] == document["operator"]["defence_rounds"]["operator_n"] for document in documents)
    assert all(document["operator_all_maps_scope"]["rounds"] == document["operator"]["all_maps"]["defence_rounds"]["operator_n"] for document in documents)
    assert sorted(document["operator_all_maps_scope"]["rounds"] for document in documents) == [8, 10]
    assert all(document["operator_all_maps_scope"]["matches"] == 1 for document in documents)
    assert all(json.loads((tmp_path / "teams" / entry["slug"] / "profile.json").read_text())["scope"] == {"matches": 1, "start": "2026-01-01", "end": "2026-01-01"} for entry in entries)
    assert json.loads((tmp_path / "players" / "cloud9.json").read_text())["scope"] == {"matches": 0, "start": None, "end": None}
    assert all('"team_id"' not in path.read_text() for path in tmp_path.rglob("*.json"))
    assert result["name_collisions"] == 1
    assert result["name_fallback_matches"] == 0
    assert result["public_team_id_keys"] == 0
    assert result["scope_operator_all_maps_matches"] == result["scope_operator_all_maps_team_maps"] == 4
    target_slug = next(entry["slug"] for entry, document in zip(entries, documents) if document["operator_scope"]["rounds"] == 5)
    for preset in metrics["vct"]["operator_presets"]:
        if preset["team_id"] == "fake-t1":
            preset.pop("all_maps")
    export_data(
        rounds, zones, callouts, metrics, {}, {"fake-series-01": "vct"}, info, tmp_path,
        team_metadata_names={"fake-t1": "Shared", "fake-t2": "Shared"}, preserve_existing=True,
    )
    updated = json.loads((tmp_path / "teams" / target_slug / "testmap.json").read_text())
    assert "all_maps" not in updated["operator"]
    assert "operator_all_maps_scope" not in updated


def test_opponent_history_distinguishes_same_named_teams(tmp_path: Path) -> None:
    """Only the selected team ID determines which matches and opponents count."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1)
    row = extract_series(source)[0]
    opponents, series, events = _cloud9_series_opponents(
        {"vct": [row], "gc": []},
        {"vct": {"fake-t1": "Cloud9", "fake-t2": "Cloud9"}, "gc": {}},
        {"fake-series-01": {"event": "VCT Americas Fake", "scheduled_start": "2026-01-01T00:00:00Z"}},
        {("vct:fake-t2", "Cloud9"): "second-team"},
    )
    assert opponents == ["second-team"]
    assert len(series["fake-series-01"]) == 1
    assert events["vct_americas"] == {"fake-t2"}


def test_na2026_export_uses_only_current_gc_roster_while_all_uses_every_event(
    tmp_path: Path,
) -> None:
    rounds, zones, callouts, metrics, candidates = _export_inputs()
    gc_rounds: list[dict[str, object]] = []
    for row in rounds:
        current = {**row, "series_id": "gc-na-2026", "event": "Game Changers NA - Split 1 2026"}
        current["scheduled_start"] = "2026-06-01T00:00:00Z"
        gc_rounds.append(current)
        older = copy.deepcopy(row)
        older["series_id"] = "gc-championship-2025"
        older["event"] = "Game Changers Championship - 2025"
        older["scheduled_start"] = "2025-12-01T00:00:00Z"
        older_players = older["players"]
        assert isinstance(older_players, dict)
        for player in older_players.values():
            assert isinstance(player, dict)
            if player["side"] == "defender":
                player.update({"team_id": "gamma", "team_name": "Gamma", "name": "Gamma Player"})
            else:
                player.update({"team_id": "delta", "team_name": "Delta", "name": "Delta Player"})
        gc_rounds.append(older)

    gc_series = {"gc-na-2026": "gc", "gc-championship-2025": "gc"}
    gc_info = {
        "gc-na-2026": {
            "event": "Game Changers NA - Split 1 2026",
            "date": "2026-06-01",
            "scheduled_start": "2026-06-01T00:00:00Z",
        },
        "gc-championship-2025": {
            "event": "Game Changers Championship - 2025",
            "date": "2025-12-01",
            "scheduled_start": "2025-12-01T00:00:00Z",
        },
    }
    common = (gc_rounds, zones, callouts, {"vct": {}, "gc": {}}, {"vct": {}, "gc": {}})
    na_result = export_data(
        *common,
        gc_series,
        gc_info,
        tmp_path / "na2026",
        history_settings={"vct": "all", "gc": "na2026"},
    )
    all_result = export_data(
        *common,
        gc_series,
        gc_info,
        tmp_path / "all",
        history_settings={"vct": "all", "gc": "all"},
    )

    assert na_result["gc_coverage_all_team_maps"] == 2
    assert all_result["gc_coverage_all_team_maps"] == 3


def test_data_period_uses_scheduled_start_or_date_of_contributing_series() -> None:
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

    assert _data_period(rows, series_info) == {"start": "2025-01-17", "end": "2026-09-02"}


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
        "series": 3,
        "rounds": 3,
        "first_match_date": "2025-01-16",
        "last_match_date": "2025-08-31",
    }


def test_self_scout_copy_uses_second_person_for_each_card_kind() -> None:
    utility_headline, utility_plan = _self_scout_copy(
        {"kind": "utility", "ability": "turret", "agent": "killjoy", "map": "ascent", "spot": "A Main", "k": 4, "n": 8, "league_rate": 0.5}
    )
    attack_headline, attack_plan = _self_scout_copy(
        {"kind": "attack_plan", "site": "B", "k": 4, "n": 8, "league_rate": 0.5}
    )
    weak_headline, weak_plan = _self_scout_copy(
        {"kind": "weak_spot", "title": "lost opening duel", "k": 2, "n": 8, "league_rate": 0.5}
    )

    assert utility_headline.startswith("Your ") and "cast from A Main" in utility_headline
    assert "league Killjoy on Ascent: 50%" in utility_headline
    assert "4 of the 8 defence rounds where you used it before or within 20 s after barriers drop" in utility_headline
    assert utility_plan == "When you cast Turret from A Main, vary where you cast it from and protect the approach."
    assert "setup" not in utility_plan
    assert _self_scout_copy({"kind": "utility", "ability": "recon-bolt", "spot": "Mid Window"})[1] == "When you cast Recon Bolt from Mid Window, vary your scan timing and the line you use."
    assert attack_headline.startswith("Your lighter site") and attack_plan.startswith("Review these rounds")
    assert weak_headline.startswith("You won 2/8 rounds") and weak_plan.startswith("Review these rounds")
    common_headline, common_plan = _self_scout_copy(
        {"team_specific": False, "k": 2, "n": 8, "league_rate": 0.5}
    )
    assert common_headline == "Your pattern appears in 2/8 rounds (league 50%)."
    assert "league Killjoy on Ascent: 50%" in utility_headline
    assert "common in the league" not in common_headline
    assert "team-specific" not in common_plan


def test_coverage_stats_count_card_buckets_features_and_hidden_tabs() -> None:
    team_maps = {
        ("vct", "Alpha", "ascent"),
        ("vct", "Bravo", "lotus"),
    }
    today_counts = {
        ("vct", "Alpha", "ascent"): 3,
        ("vct", "Bravo", "lotus"): 0,
    }
    hidden_tabs = {
        ("vct", "Alpha", "ascent"): {"weak_spots"},
        ("vct", "Bravo", "lotus"): {"attack_plan", "utility"},
    }
    feature_counts = {
        ("vct", "Alpha", "ascent"): Counter({"c": 2, "a40": 1}),
    }

    result = _coverage_stats(today_counts, hidden_tabs, feature_counts, team_maps)

    assert result["team_maps"] == 2
    assert result["use_today_0"] == result["use_today_3"] == 1
    assert result["hidden_tab_weak_spots"] == 1
    assert result["hidden_tab_attack_plan"] == result["hidden_tab_utility"] == 1
    assert result["cards_per_feature_c"] == 2 and result["cards_per_feature_a40"] == 1


def test_today_scopes_only_include_rendered_on_map_and_other_map_cards() -> None:
    assert _today_scopes(
        [
            {"scope": "on_map", "descriptive": True},
            {"scope": "all_maps"},
            {"scope": "other_map"},
        ]
    ) == {"on_map", "other_map"}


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
        "placebo_rate": 0.3,
    }
    validation["vct"]["features"]["c"].update({
        "model_rate": 0.7,
        "baseline_rate": 0.4,
        "difference_interval": [0.1, 0.4],
        "n": 20,
    })
    validation["vct"]["public_card_test"] = {
        "cards": 3, "selected_cards": 4, "excluded_no_casts": 1,
        "team_maps": 5, "use_today_reads": 4, "card_rounds": 8, "unique_rounds": 6, "matches": 3,
        "use_today_by_kind": {"utility_on_map": 2, "utility_other_map": 1, "attack_plan": 0, "weak_spot": 1, "other": 0},
        "use_today": {"cards": 1, "selected_cards": 2, "excluded_no_casts": 1,
                      "team_maps": 5, "use_today_reads": 4, "card_rounds": 5, "unique_rounds": 4, "matches": 1,
                      "use_today_by_kind": {"utility_on_map": 2, "utility_other_map": 1, "attack_plan": 0, "weak_spot": 1, "other": 0},
                      "rounds": 5, "hit_rate": 0.6, "baseline_rate": 0.2,
                      "difference": 0.4, "difference_interval": [0.1, 0.7]},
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
    public_items = [
        item
        for section in ("today", "attack_plan", "utility", "weak_spots", "habit_items")
        for item in alpha[section]
    ]
    assert "validation" not in index
    assert index["public_card_test"]["vct"] == validation["vct"]["public_card_test"]
    assert index["public_card_test"]["vct"]["use_today"]["use_today_by_kind"]["utility_other_map"] == 1
    assert index["public_card_test"]["vct"]["use_today"]["unique_rounds"] == 4
    assert index["team_specific_headline"] == {"vct": False, "gc": False}
    assert index["team_specific_other_history_mean_rate"]["vct"] == 0.3
    assert index["headline"]["vct"] == {
        "model_rate": 0.7,
        "league_rate": 0.4,
        "difference": 0.3,
        "difference_interval": [0.1, 0.4],
        "n": 20,
    }
    assert index["headline"]["gc"]["model_rate"] is None
    assert index["method"].startswith("Each utility read is built from earlier matches")
    assert alpha["data_period"] == {"start": "2026-01-01", "end": "2026-01-01"}
    assert all(stands_out(item) and item["n"] >= 8 for item in public_items)
    assert all("matches_total" not in item for item in public_items)
    assert all("team_specific" not in item and "descriptive" not in item for item in public_items)
    assert all("note" not in item and "validated" not in item for item in public_items)
    assert all(not any(key.endswith("_summary") for key in item) for item in public_items)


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

    renamed_directory = output_directory / "teams" / "renamed-alpha"
    stale_team_map = renamed_directory / "stale-map.json"
    preserved_note = renamed_directory / "review.txt"
    stale_team_map.write_text("{}", encoding="utf-8")
    preserved_note.write_text("keep", encoding="utf-8")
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

    assert not stale_team_map.exists()
    assert preserved_note.read_text(encoding="utf-8") == "keep"
    assert all(
        _without_match_totals(json.loads(path.read_text(encoding="utf-8")))
        == json.loads(path.read_text(encoding="utf-8"))
        for path in output_directory.rglob("*.json")
    )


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
    (work / "context.json").write_text("{}", encoding="utf-8")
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
        "all.export.profiles",
        "all.export.largest_new_file_bytes",
        "all.export.public_files",
        "all.export.public_max_bytes",
        "all.export.oversize_files",
        "all.export.plant_violations",
        "all.export.scope_team_maps",
        "all.export.scope_operator_matches",
        "all.export.scope_operator_all_maps_matches",
        "all.export.scope_operator_all_maps_team_maps",
        "all.export.name_collisions",
        "all.export.name_fallback_matches",
        "all.export.public_team_id_keys",
        "all.export.scope_defence_matches",
        "all.vct.use_today_0",
        "all.vct.use_today_1",
        "all.vct.use_today_2",
        "all.vct.use_today_3",
        "all.gc.use_today_0",
        "all.gc.use_today_1",
        "all.gc.use_today_2",
        "all.gc.use_today_3",
    }
    expected_reports |= {f"all.export.cube_{index}_{label}" for index in range(1, 4) for label in ("rounds", "cells")}
    expected_reports |= {
        f"all.{group}.coverage.{subset}.{metric}"
        for group in ("vct", "gc")
        for subset in ("all", "cloud9_opponents")
        for metric in (
            "team_maps",
            *(f"use_today_{count}" for count in range(4)),
            *(f"hidden_tab.{tab}" for tab in ("attack_plan", "utility", "weak_spots", "habits")),
            *(f"cards_per_feature.{feature}" for feature in ("a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x")),
        )
    }
    assert len(lines) == len(expected_reports)
    assert {line.split("\t")[1] for line in lines} == expected_reports
    assert (output_directory / "index.json").is_file()
    alpha = json.loads((output_directory / "teams" / "alpha" / "testmap.json").read_text(encoding="utf-8"))
    recommendations = [
        item
        for section in ("today", "attack_plan", "utility", "weak_spots")
        for item in alpha[section]
    ]
    assert all(stands_out(item) for item in recommendations)
    assert all("validated" not in item and "note" not in item for item in recommendations)
    assert all(item["n"] >= 8 for item in recommendations)


def test_fake_export_tool_is_deterministic(tmp_path: Path) -> None:
    output = tmp_path / "fake-output"
    command = [str(_ROOT / ".venv" / "bin" / "python"), str(_ROOT / "tools" / "make_fake_export.py"), "--output", str(output)]
    first = subprocess.run(command, cwd=_ROOT, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    first_files = {path.relative_to(output): path.read_bytes() for path in output.rglob("*.json")}
    recommendations = [
        item
        for path in output.glob("teams/*/*.json")
        if path.name != "profile.json"
        for section in ("today", "attack_plan", "utility", "weak_spots")
        for item in json.loads(path.read_text(encoding="utf-8"))[section]
    ]
    assert all(stands_out(item) for item in recommendations)
    assert all("validated" not in item and "note" not in item for item in recommendations)
    assert all(item["n"] >= 8 for item in recommendations)
    assert all("map_pool" in json.loads(path.read_text(encoding="utf-8")) for path in output.glob("teams/*/profile.json"))
    player_cards = json.loads((output / "teams" / "fake-alpha" / "fakemapa.json").read_text(encoding="utf-8"))["players"]
    assert 1 <= len(player_cards) <= 5
    assert all(card["n"] >= 8 for card in player_cards)
    habits = json.loads((output / "teams" / "fake-alpha" / "fakemapa.json").read_text(encoding="utf-8"))["habits"]
    assert 1 <= len(habits) <= 5
    assert all(habit["n"] >= 8 for habit in habits)
    second = subprocess.run(command, cwd=_ROOT, capture_output=True, text=True, check=False)
    assert second.returncode == 0, second.stderr
    second_files = {path.relative_to(output): path.read_bytes() for path in output.rglob("*.json")}
    assert first_files
    assert (output / "index.json").is_file()
    assert all(item["k"] <= item["n"] for item in recommendations)
    assert first_files == second_files
    demo = _ROOT / "web" / "public" / "data-fake"
    committed = {path.relative_to(demo): json.loads(path.read_text(encoding="utf-8")) for path in demo.rglob("*.json")}
    assert committed == {path: json.loads(content) for path, content in first_files.items()}


def test_readme_data_and_riot_notices_and_code_license_are_present() -> None:
    readme = (_ROOT / "README.md").read_text(encoding="utf-8")
    license_text = (_ROOT / "LICENSE").read_text(encoding="utf-8")
    riot_notice = (
        "This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. "
        "Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc."
    )
    assert "## Data and notices" in readme
    assert "official GRID esports data" in readme and "shown only as aggregates" in readme
    assert "The repository and the app contain aggregates of this data only." in readme
    assert "Raw data is not included" not in readme
    assert "STL_DATA_DIR" in readme and "valorant-api.com" in readme
    assert "The MIT License in `LICENSE` covers this code only, not GRID data." in readme
    assert riot_notice in readme
    assert "Copyright (c) 2026 the project contributors" in license_text