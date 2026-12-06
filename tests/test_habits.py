"""Tests for ranking reliable player habits."""

from __future__ import annotations

from pipeline.habits import rank_habits, rank_habits_by_team_map


def test_rank_habits_labels_thresholds_and_sorts_by_score() -> None:
    cards = {
        ("Alpha", "testmap", "p1", "jett"): {
            "name": "Player One",
            "team": "Alpha",
            "map": "testmap",
            "agent": "jett",
            "n": 10,
            "zones": {"A": 7, "B": 3},
            "top_zone": "A",
            "share": 0.70,
        },
        ("Alpha", "testmap", "p2", "reyna"): {
            "name": "Player Two",
            "team": "Alpha",
            "map": "testmap",
            "agent": "reyna",
            "n": 10,
            "zones": {"B": 6, "A": 4},
            "top_zone": "B",
            "share": 0.60,
        },
        ("Bravo", "testmap", "p3", "omen"): {
            "name": "Player Three",
            "team": "Bravo",
            "map": "testmap",
            "agent": "omen",
            "n": 10,
            "zones": {"A": 5.5, "B": 4.5},
            "top_zone": "A",
            "share": 0.55,
        },
        ("Bravo", "testmap", "p4", "sage"): {
            "name": "Player Four",
            "team": "Bravo",
            "map": "testmap",
            "agent": "sage",
            "n": 100,
            "zones": {"A": 54, "B": 46},
            "top_zone": "A",
            "share": 0.54,
        },
    }
    holdout = {
        ("Alpha", "testmap", "p1", "jett"): {
            "test_n": 5,
            "test_hits": 4,
            "league_zones": {"A": 2, "B": 8},
        },
        ("Alpha", "testmap", "p2", "reyna"): {
            "test_n": 4,
            "test_hits": 0,
            "league_zones": {"B": 3, "A": 7},
        },
        ("Bravo", "testmap", "p3", "omen"): {
            "test_n": 0,
            "test_hits": 0,
            "league_zones": {"A": 4, "B": 6},
        },
    }

    ranked = rank_habits(cards, holdout)

    assert [item["label"] for item in ranked] == ["Strong", "Lean", "Lean", "Changes often"]
    assert [item["player"] for item in ranked] == [
        "Player One",
        "Player Two",
        "Player Three",
        "Player Four",
    ]
    assert ranked[0]["held_k"] == 4
    assert ranked[0]["held_n"] == 5
    assert ranked[0]["vs_league_pp"] == 50.0
    assert ranked[1]["held_k"] == 0
    assert ranked[1]["held_n"] == 4
    assert ranked[2]["held_k"] == 0
    assert ranked[2]["held_n"] == 0
    assert ranked[0]["baseline"] == "insufficient"
    assert ranked[0]["league_n"] == 10
    available = rank_habits(
        cards,
        {
            **holdout,
            ("Alpha", "testmap", "p1", "jett"): {
                **holdout[("Alpha", "testmap", "p1", "jett")],
                "habit_league_zones": {"A": 12, "B": 8},
            },
        },
    )
    assert available[0]["baseline"] == "available"
    assert len(rank_habits(cards, holdout, top=1)) == 1


def test_rank_habits_uses_share_minus_point_zero_five_without_enough_tests() -> None:
    cards = {
        ("Alpha", "testmap", "p1", "jett"): {
            "name": "Player One",
            "team": "Alpha",
            "map": "testmap",
            "agent": "jett",
            "n": 10,
            "zones": {"A": 8},
            "top_zone": "A",
            "share": 0.8,
        }
    }
    ranked = rank_habits(cards, {})

    assert ranked[0]["held_k"] == 0
    assert ranked[0]["held_n"] == 0


def test_rank_habits_uses_the_most_played_agent_for_each_player() -> None:
    cards = {
        ("Alpha", "testmap", "p1", "jett"): {
            "name": "Player One",
            "team": "Alpha",
            "map": "testmap",
            "agent": "jett",
            "n": 10,
            "zones": {"A": 9, "B": 1},
            "top_zone": "A",
            "share": 0.9,
        },
        ("Alpha", "testmap", "p1", "omen"): {
            "name": "Player One",
            "team": "Alpha",
            "map": "testmap",
            "agent": "omen",
            "n": 12,
            "zones": {"B": 7, "A": 5},
            "top_zone": "B",
            "share": 7 / 12,
        },
    }

    ranked = rank_habits(cards, {})

    assert len(ranked) == 1
    assert ranked[0]["agent"] == "omen"
    assert ranked[0]["k"] == 7
    assert ranked[0]["n"] == 12


def test_rank_habits_are_top_per_team_map_and_count_strong_maps_before_truncation() -> None:
    cards = {}
    for team, map_name, player, share in (
        ("Alpha", "mapa", "A1", 0.72),
        ("Alpha", "mapa", "A2", 0.60),
        ("Bravo", "mapa", "B1", 0.71),
        ("Bravo", "mapb", "B2", 0.75),
    ):
        key = (team, map_name, player, "jett")
        cards[key] = {
            "name": player,
            "team": team,
            "map": map_name,
            "agent": "jett",
            "n": 10,
            "zones": {"A": round(share * 10)},
            "top_zone": "A",
            "share": share,
        }

    habits, strong_maps = rank_habits_by_team_map(cards, {}, top=1)

    assert {(item["team"], item["map"]) for item in habits} == {
        ("Alpha", "mapa"),
        ("Bravo", "mapa"),
        ("Bravo", "mapb"),
    }
    assert strong_maps == 3
