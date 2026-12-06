"""Synthetic-round tests for privacy-safe opponent recommendations."""

from __future__ import annotations

import json

from pipeline.recommend import (
    _item,
    _rate,
    _recent_key,
    _score,
    _situation_title,
    _utility_casts,
    _watch_rows,
    attack_plan,
    today_top3,
    utility_to_clear,
    weak_spots,
)


_ZONES = {
    "testmap": {
        "sites": [
            {"letter": "A", "x": 0, "y": 0},
            {"letter": "B", "x": 1_000, "y": 0},
        ],
        "callouts": [
            {"x": 0, "y": 0, "super": "A", "region": "A Main"},
            {"x": 1_000, "y": 0, "super": "B", "region": "B Main"},
        ],
    }
}
_CALLOUTS = {"testmap": {"callouts": _ZONES["testmap"]["callouts"]}}


def _round(
    *,
    number: int,
    defender: str,
    attacker: str,
    winner: str = "defender",
    opening_winner: str = "defender",
    thin_site: str = "B",
    cast_spot: str = "A",
    buy_end: float | None = None,
) -> dict[str, object]:
    """Build a fake extracted round with aggregate-ready positions and casts."""
    players: dict[str, dict[str, object]] = {}
    t20: dict[str, list[int]] = {}
    t40: dict[str, list[int]] = {}
    for index in range(5):
        player_id = f"{defender.lower()}_{index}"
        players[player_id] = {
            "name": f"{defender} Player {index}",
            "team_name": defender,
            "side": "defender",
            "agent": "killjoy" if index == 0 else "jett",
            "loadout_value": 4_000,
        }
        position = [50, 0] if thin_site == "B" else [950, 0]
        t20[player_id] = position
        t40[player_id] = position
    for index in range(5):
        player_id = f"{attacker.lower()}_{index}"
        players[player_id] = {
            "name": f"{attacker} Player {index}",
            "team_name": attacker,
            "side": "attacker",
            "agent": "jett",
            "loadout_value": 4_000,
        }
    cast_player = f"{defender.lower()}_0"
    casts = [
        {
            "player": cast_player,
            "ability": "turret",
            "t": 10,
            "x": 50 if cast_spot == "A" else 950,
            "y": 0,
        }
    ]
    return {
        "series_id": "fake-series",
        "game_id": f"fake-game-{number // 13}",
        "game_index": number // 13,
        "map": "testmap",
        "round_number": number % 13 + 1,
        "buy_end": float(number if buy_end is None else buy_end),
        "started_at": f"2026-01-01T00:{number:02d}:00Z",
        "players": players,
        "samples": {"t20": t20, "t40": t40},
        "deaths": {},
        "casts": casts,
        "plant": [950, 0],
        "winner_side": winner,
        "first_kill": {"killer_side": opening_winner, "t": 10},
    }


def test_score_rate_item_and_situation_title_signs() -> None:
    assert _rate(2, 4) == 0.5
    assert _rate(0, 0) == 0.0
    assert _score(0.75, 0.5, 16) > 0
    assert _score(0.25, 0.5, 16, reverse=True) > 0
    assert _score(0.75, 0.5, 16, reverse=True) < 0
    item = _item(
        feature="f",
        title="weak",
        line="Won 2/8 rounds.",
        k=2,
        n=8,
        league_k=4,
        league_n=8,
        watch=[],
        reverse=True,
    )
    assert item["rate"] == 0.25
    assert item["score"] > 0
    assert _situation_title("defender:opening:lost") == "Defenders lost the opening duel"


def test_watch_rows_are_recent_id_free_round_references() -> None:
    old = {"series_id": "private-id", "round_number": 1, "buy_end": 1, "game_index": 0}
    new = {"series_id": "private-id", "round_number": 2, "buy_end": 2, "game_index": 1}
    assert _recent_key(new) > _recent_key(old)
    watch = _watch_rows(
        [(old, 20, "old note"), (new, 40, "new note")],
        {"private-id": {"event": "Fake Event", "date": "2026-01-01"}},
    )
    assert watch[0] == {
        "event": "Fake Event",
        "date": "2026-01-01",
        "map_number": 2,
        "round_number": 2,
        "t": 40,
        "note": "new note",
    }
    assert all(set(row) == {"event", "date", "map_number", "round_number", "t", "note"} for row in watch)
    serialized = json.dumps(watch)
    assert "private-id" not in serialized
    assert "uuid" not in serialized.lower()
    assert "coordinates" not in serialized.lower()


def test_attack_plan_reports_both_windows_attack_stats_and_k_n_lines() -> None:
    rounds = [
        _round(number=index + 1, defender="Alpha", attacker="Bravo", winner="attacker")
        for index in range(10)
    ] + [
        _round(
            number=index + 11,
            defender="Bravo",
            attacker="Charlie",
            thin_site="A" if index == 0 else "B",
        )
        for index in range(10)
    ]

    items = attack_plan(rounds, _ZONES, "Alpha", "testmap")

    assert {item["feature"] for item in items} == {"a"}
    assert {item["title"] for item in items} == {
        "Thin site at 0:20: B",
        "Thin site at 0:40: B",
    }
    assert all(item["k"] == 10 and item["n"] == 10 for item in items)
    assert all(item["score"] > 0 for item in items)
    assert all(f"{item['k']}/{item['n']}" in item["line"] for item in items)
    assert all(item["site_attack_stats"]["team_n"] == 10 for item in items)
    assert all(item["watch"] and len(item["watch"]) <= 12 for item in items)


def test_utility_to_clear_uses_casts_by_twenty_and_league_share() -> None:
    rounds = [
        _round(number=index + 1, defender="Alpha", attacker="Bravo", cast_spot="A")
        for index in range(6)
    ] + [
        _round(
            number=index + 7,
            defender="Bravo",
            attacker="Charlie",
            cast_spot="A" if index == 0 else "B",
        )
        for index in range(6)
    ]
    rounds[0]["casts"].append({"player": "alpha_1_0", "ability": "turret", "t": 25, "x": 50, "y": 0})

    raw_casts = _utility_casts(rounds, _CALLOUTS, "testmap")
    items = utility_to_clear(rounds, _ZONES, _CALLOUTS, "Alpha", "testmap")

    assert len(raw_casts) == 12
    assert len(items) == 1
    item = items[0]
    assert item["feature"] == "c"
    assert item["k"] == item["n"] == 6
    assert item["league_k"] == 1 and item["league_n"] == 6
    assert item["score"] > 0
    assert "6/6" in item["line"]
    assert item["watch"] and all("id" not in row for row in item["watch"])


def test_weak_spots_require_eight_rounds_and_score_league_minus_team() -> None:
    team_rounds = [
        _round(
            number=index + 1,
            defender="Alpha",
            attacker="Bravo",
            winner="attacker",
            opening_winner="attacker",
        )
        for index in range(8)
    ]
    league_rounds = [
        _round(
            number=index + 9,
            defender="Bravo",
            attacker="Charlie",
            winner="attacker" if index == 0 else "defender",
            opening_winner="attacker",
        )
        for index in range(8)
    ]

    items = weak_spots(team_rounds + league_rounds, "Alpha", "testmap")

    opening_loss = next(item for item in items if "lost the opening" in item["title"].lower())
    assert opening_loss["k"] == 0
    assert opening_loss["n"] == 8
    assert opening_loss["league_k"] == 7
    assert opening_loss["league_n"] == 8
    assert opening_loss["score"] > 0
    assert "0/8" in opening_loss["line"]
    assert opening_loss["watch"] and len(opening_loss["watch"]) <= 12


def test_today_top3_enforces_confidence_and_feature_diversity() -> None:
    items = [
        {"feature": "a40", "title": "a1", "score": 5, "n": 10},
        {"feature": "a40", "title": "a2", "score": 4, "n": 10},
        {"feature": "a40", "title": "a3", "score": 3, "n": 10},
        {"feature": "c", "title": "c1", "score": 2, "n": 8},
        {"feature": "f", "title": "f1", "score": 1, "n": 7},
    ]

    selected = today_top3(items)

    assert [item["title"] for item in selected] == ["a1", "a2", "c1"]
    assert max(sum(item["feature"] == feature for item in selected) for feature in {item["feature"] for item in selected}) <= 2