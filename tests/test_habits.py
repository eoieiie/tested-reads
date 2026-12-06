"""Tests for ranking reliable player habits."""

from __future__ import annotations

from pipeline.habits import rank_habits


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
