"""Tests for UTC series dates and stable game ordering."""

from datetime import datetime, timezone

from pipeline.chronology import game_order, game_precedes_test, parse_scheduled_start


def test_scheduled_start_is_parsed_and_normalized_to_utc() -> None:
    assert parse_scheduled_start("2026-01-01T03:00:00+03:00") == datetime(
        2026, 1, 1, tzinfo=timezone.utc
    )
    assert parse_scheduled_start("2026-01-01") == datetime(
        2026, 1, 1, tzinfo=timezone.utc
    )
    assert parse_scheduled_start("not-a-date") is None
    assert parse_scheduled_start(None) is None


def test_game_order_prefers_game_index_then_numeric_game_id() -> None:
    assert game_order({"game_index": 2, "game_id": "game-8"}) == (0, 2, "game-8")
    assert game_order({"game_id": "game-12"}) == (0, 12, "game-12")
    assert game_order({"game_id": "game-final"}) == (1, 0, "game-final")


def test_game_precedes_test_uses_dates_across_series_and_order_within_one() -> None:
    series_starts = {
        "earlier": parse_scheduled_start("2026-01-01T00:00:00Z"),
        "later": parse_scheduled_start("2026-01-02T00:00:00Z"),
    }
    game_orders = {
        ("same", "first"): (0, 1, "first"),
        ("same", "last"): (0, 2, "last"),
    }

    assert game_precedes_test(("earlier", "g1"), ("later", "g1"), series_starts, {})
    assert not game_precedes_test(("later", "g1"), ("earlier", "g1"), series_starts, {})
    assert game_precedes_test(("same", "first"), ("same", "last"), series_starts, game_orders)
    assert not game_precedes_test(("same", "last"), ("same", "first"), series_starts, game_orders)
    assert not game_precedes_test(("unknown", "g1"), ("later", "g1"), series_starts, {})