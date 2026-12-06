"""Helpers for ordering series and games by scheduled match chronology."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def parse_scheduled_start(value: Any) -> datetime | None:
    """Parse an ISO scheduled start as a timezone-aware UTC datetime."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def game_order(round_data: dict[str, Any]) -> tuple[int, int, str]:
    """Return a stable game order, preferring the extracted game index."""
    index = round_data.get("game_index")
    if isinstance(index, (int, float)) and not isinstance(index, bool):
        return 0, int(index), str(round_data.get("game_id", ""))
    game_id = str(round_data.get("game_id", ""))
    digits = ""
    for character in reversed(game_id):
        if not character.isdigit():
            break
        digits = character + digits
    if digits:
        return 0, int(digits), game_id
    return 1, 0, game_id


def game_precedes_test(
    game: tuple[str, str],
    test_game: tuple[str, str],
    series_starts: dict[str, datetime],
    game_orders: dict[tuple[str, str], tuple[int, int, str]],
) -> bool:
    """Use scheduled dates across series and game order only within one series."""
    game_start = series_starts.get(game[0])
    test_start = series_starts.get(test_game[0])
    if game[0] != test_game[0]:
        return game_start is not None and test_start is not None and game_start < test_start
    if game_start is not None and test_start is not None and game_start != test_start:
        return game_start < test_start
    game_order_value = game_orders.get(game, (1, 0, game[1]))
    test_order_value = game_orders.get(test_game, (1, 0, test_game[1]))
    return game_order_value < test_order_value