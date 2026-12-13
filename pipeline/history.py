"""Select group-specific team histories and compare adoption candidates."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pipeline.chronology import parse_scheduled_start
from pipeline.team_names import team_id

DEFAULT_HISTORY = {"vct": "all", "gc": "na2026"}
_HISTORY_PATTERN = re.compile(r"^(?:na2026|all|recent:(?:6|10)|days:(?:180|365))$")


def validate_history(history: str) -> str:
    """Validate and return one supported history selector."""
    if not isinstance(history, str) or not _HISTORY_PATTERN.fullmatch(history):
        raise ValueError(f"unsupported history variant: {history}")
    return history


def load_history_settings(path: str | Path | None = None) -> dict[str, str]:
    """Load one history setting per group, keeping VCT fixed to all history."""
    settings = dict(DEFAULT_HISTORY)
    if path is not None and Path(path).is_file():
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("history settings must be an object")
        if "gc" in data:
            settings["gc"] = validate_history(data["gc"])
        if "vct" in data and data["vct"] != "all":
            raise ValueError("VCT history is always all")
    settings["vct"] = "all"
    return settings


def history_for_group(settings: dict[str, str], group: str) -> str:
    """Return a group's configured history, forcing VCT to all."""
    if group not in {"vct", "gc"}:
        raise ValueError(f"unsupported group: {group}")
    return "all" if group == "vct" else validate_history(settings.get(group, "na2026"))


def _series_for_team(
    rounds: list[dict[str, Any]], team: str, reference_time: Any
) -> dict[str, tuple[datetime, str]]:
    """Collect the team's dated series strictly before a reference time."""
    reference = parse_scheduled_start(reference_time)
    if reference is None:
        return {}
    series: dict[str, tuple[datetime, str]] = {}
    for row in rounds:
        start = parse_scheduled_start(row.get("scheduled_start"))
        series_id = str(row.get("series_id", ""))
        players = row.get("players", {})
        if (
            not series_id
            or start is None
            or start >= reference
            or not isinstance(players, dict)
            or not any(isinstance(player, dict) and team_id(player) == team for player in players.values())
        ):
            continue
        event = str(row.get("event", ""))
        previous = series.get(series_id)
        if previous is None or start < previous[0]:
            series[series_id] = (start, event)
    return series


def select_team_history(
    rounds: list[dict[str, Any]], team: str, reference_time: Any, history: str
) -> list[dict[str, Any]]:
    """Select a team's own earlier rounds for the requested history window."""
    history = validate_history(history)
    series = _series_for_team(rounds, team, reference_time)
    selected = set(series)
    if history == "na2026":
        selected = {
            series_id
            for series_id, (_start, event) in series.items()
            if event.startswith("Game Changers NA - ") and "2026" in event
        }
    elif history.startswith("recent:"):
        count = int(history.split(":", 1)[1])
        ordered = sorted(series, key=lambda key: (series[key][0], key))
        selected = set(ordered[-count:])
    elif history.startswith("days:"):
        reference = parse_scheduled_start(reference_time)
        assert reference is not None
        days = int(history.split(":", 1)[1])
        earliest = reference - timedelta(days=days)
        selected = {
            series_id for series_id, (start, _event) in series.items() if start >= earliest
        }
    return [row for row in rounds if str(row.get("series_id", "")) in selected]


def league_before(
    rounds: list[dict[str, Any]], team: str, reference_time: Any
) -> list[dict[str, Any]]:
    """Return every dated pre-reference round from other teams, without region filters."""
    reference = parse_scheduled_start(reference_time)
    if reference is None:
        return []
    result: list[dict[str, Any]] = []
    for row in rounds:
        start = parse_scheduled_start(row.get("scheduled_start"))
        players = row.get("players", {})
        if start is None or start >= reference or not isinstance(players, dict):
            continue
        if any(isinstance(player, dict) and team_id(player) != team for player in players.values()):
            result.append(row)
    return result


def team_map_history_rounds(
    rounds: list[dict[str, Any]],
    team: str,
    map_name: str,
    reference_time: Any,
    history: str,
) -> list[dict[str, Any]]:
    """Build deduplicated team and all-opponent rows for one app team-map card set."""
    own_rows = [
        row
        for row in select_team_history(rounds, team, reference_time, history)
        if str(row.get("map", "")).lower() == map_name.lower()
    ]
    own_keys = {
        (
            str(row.get("series_id", "")),
            str(row.get("game_id", row.get("game_index", ""))),
            str(row.get("round_number", "")),
        )
        for row in own_rows
    }
    combined = {
        (
            str(row.get("series_id", "")),
            str(row.get("game_id", row.get("game_index", ""))),
            str(row.get("round_number", "")),
        ): row
        for row in own_rows
    }
    for row in league_before(rounds, team, reference_time):
        if str(row.get("map", "")).lower() != map_name.lower():
            continue
        key = (
            str(row.get("series_id", "")),
            str(row.get("game_id", row.get("game_index", ""))),
            str(row.get("round_number", "")),
        )
        if key in own_keys:
            continue
        players = row.get("players", {})
        if not isinstance(players, dict):
            continue
        other_players = {
            player_id: player
            for player_id, player in players.items()
            if not isinstance(player, dict) or team_id(player) != team
        }
        if other_players:
            combined[key] = {**row, "players": other_players}
    return list(combined.values())


def choose_adopted_variant(
    comparisons: dict[str, dict[str, Any]],
) -> tuple[str, str]:
    """Choose the best eligible non-baseline variant under the specified gates."""
    baseline = comparisons.get("na2026")
    if not isinstance(baseline, dict):
        raise ValueError("na2026 comparison is required")
    base_interval = baseline.get("c_difference_interval", [None, None])
    base_difference = baseline.get("c_difference")
    if (
        not isinstance(base_interval, list)
        or len(base_interval) != 2
        or not isinstance(base_difference, (int, float))
    ):
        raise ValueError("na2026 c comparison is incomplete")
    base_i = baseline.get("coverage_i_share")
    base_ii = baseline.get("coverage_ii_share")
    qualifying: list[tuple[str, dict[str, Any]]] = []
    for variant, values in comparisons.items():
        if variant == "na2026":
            continue
        interval = values.get("c_difference_interval")
        difference = values.get("c_difference")
        if (
            isinstance(base_i, (int, float))
            and isinstance(base_ii, (int, float))
            and isinstance(values.get("coverage_i_share"), (int, float))
            and isinstance(values.get("coverage_ii_share"), (int, float))
            and values["coverage_i_share"] > base_i
            and values["coverage_ii_share"] >= base_ii
            and isinstance(interval, list)
            and len(interval) == 2
            and isinstance(interval[0], (int, float))
            and interval[0] > 0
            and isinstance(difference, (int, float))
            and difference >= base_difference - 0.01
            and values.get("c_team_specific") is True
        ):
            qualifying.append((variant, values))
    if not qualifying:
        return "na2026", "No alternative passed all four adoption gates."
    variant, _values = max(
        qualifying,
        key=lambda item: (item[1]["coverage_i_share"], item[1]["c_difference"]),
    )
    return variant, (
        f"Selected {variant}: higher set (i) coverage, no lower set (ii) coverage, "
        "positive c interval within 1.0 pp of na2026, and c team-specific check passed."
    )