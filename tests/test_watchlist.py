"""Tests for privacy-safe round references in player watchlists."""

from __future__ import annotations

from pipeline.watchlist import rounds_to_watch


_ZONES = {
    "testmap": {
        "sites": [
            {"letter": "A", "x": 0, "y": 0},
            {"letter": "B", "x": 1_000, "y": 0},
        ],
        "callouts": [
            {"x": 0, "y": 0, "super": "A", "region": "A Site"},
            {"x": 1_000, "y": 0, "super": "B", "region": "B Site"},
        ],
    }
}


def _round(number: int, buy_end: float, position: tuple[int, int]) -> dict[str, object]:
    """Return a minimal synthetic defender round."""
    return {
        "series_id": "s1",
        "game_id": "g1",
        "game_index": 1,
        "map": "testmap",
        "round_number": number,
        "buy_end": buy_end,
        "players": {
            "private-id": {
                "name": "Player One",
                "team_name": "Alpha",
                "side": "defender",
            }
        },
        "samples": {"t15": {"private-id": list(position)}},
        "deaths": {},
    }


def test_rounds_to_watch_orders_latest_limits_and_omits_ids() -> None:
    rounds = [
        _round(1, 100, (50, 0)),
        _round(2, 200, (950, 0)),
        _round(3, 300, (50, 0)),
    ]
    rounds[0]["game_index"] = 0
    rounds[1]["game_index"] = 1
    rounds[2]["game_index"] = 2
    result = rounds_to_watch(
        rounds,
        _ZONES,
        "Alpha",
        "testmap",
        "private-id",
        "A",
        limit=1,
        series_info={"s1": {"event": "Fake VCT", "date": "2026-01-01"}},
    )

    assert result == [
        {
            "event": "Fake VCT",
            "date": "2026-01-01",
            "map_number": 3,
            "round_number": 3,
            "t": 15,
            "spot": "A Site",
        }
    ]
    assert "private-id" not in str(result)


def test_rounds_to_watch_filters_side_zone_and_dead_players() -> None:
    dead = _round(4, 400, (50, 0))
    dead["deaths"] = {"private-id": 15}
    wrong_zone = _round(5, 500, (950, 0))
    wrong_team = _round(6, 600, (50, 0))
    wrong_team["players"]["private-id"]["side"] = "attacker"
    result = rounds_to_watch(
        [dead, wrong_zone, wrong_team],
        _ZONES,
        "Alpha",
        "testmap",
        "private-id",
        "A",
        series_info={"s1": {"event": "Fake VCT", "date": "2026-01-01"}},
    )

    assert result == []