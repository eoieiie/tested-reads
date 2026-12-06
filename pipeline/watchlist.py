"""Select recent, privacy-safe round references for scouting watchlists."""

from __future__ import annotations

from typing import Any

from pipeline.metrics import _position_at
from pipeline.team_names import team_id as team_identity
from pipeline.zones import spot_of, zone_of


def rounds_to_watch(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    team: str,
    map: str,
    player_id: str,
    zone: str,
    window: str = "t15",
    limit: int = 12,
    series_info: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return recent rounds where one defender held a requested zone."""
    if window not in {"t15", "t30"}:
        raise ValueError("window must be t15 or t30")
    if limit <= 0:
        return []
    map_name = map.lower()
    zone_data = zones.get(map_name)
    if not isinstance(zone_data, dict) or not zone_data.get("sites"):
        return []
    selected: list[tuple[tuple[float, str, int, int], dict[str, Any]]] = []
    for round_data in rounds:
        if str(round_data.get("map", "")).lower() != map_name:
            continue
        players = round_data.get("players", {})
        player = players.get(player_id) if isinstance(players, dict) else None
        if (
            not isinstance(player, dict)
            or team_identity(player) != team
            or player.get("side") != "defender"
        ):
            continue
        position = _position_at(round_data, player_id, window, int(window[1:]))
        if position is None or zone_of(position, zone_data["sites"]) != zone:
            continue
        series_id = str(round_data.get("series_id", ""))
        series_metadata = (series_info or {}).get(series_id, {})
        callouts = zone_data.get("callouts", [])
        spot = (
            spot_of(position, {"callouts": callouts})
            if callouts
            else zone
        )
        game_index = int(round_data.get("game_index", 0))
        round_number = int(round_data.get("round_number", 0))
        buy_end = float(round_data.get("buy_end") or 0)
        started_at = str(round_data.get("started_at", ""))
        selected.append(
            (
                (buy_end, started_at, game_index, round_number),
                {
                    "event": series_metadata.get("event", ""),
                    "date": series_metadata.get("date", ""),
                    "map_number": game_index + 1,
                    "round_number": round_number,
                    "t": int(window[1:]),
                    "spot": spot,
                },
            )
        )
    selected.sort(key=lambda item: item[0], reverse=True)
    return [record for _, record in selected[:limit]]