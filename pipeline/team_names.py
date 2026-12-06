"""Resolve stable GRID team identities and group-specific display names."""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path
from typing import Any

_TRAILING_NUMBER = re.compile(r"\s+\(\d+\)$")


def team_id(player: dict[str, Any]) -> str | None:
    """Return a player's GRID team ID, falling back to the available team name."""
    value = player.get("team_id")
    if value is None or not str(value):
        value = player.get("team_name")
    return str(value) if value is not None and str(value) else None


def load_team_names(path: str | Path) -> dict[str, str]:
    """Read GRID team IDs and canonical display names from metadata CSV."""
    with Path(path).open(encoding="utf-8", newline="") as metadata_file:
        return {
            str(row["team_id"]): str(row["name"])
            for row in csv.DictReader(metadata_file)
            if row.get("team_id") and row.get("name")
        }


def display_team_names(
    rounds: list[dict[str, Any]], metadata_names: dict[str, str]
) -> dict[str, str]:
    """Resolve team IDs to names, removing an ordinal suffix only when unique."""
    observed: dict[str, str] = {}
    for round_data in rounds:
        players = round_data.get("players", {})
        if not isinstance(players, dict):
            continue
        for player in players.values():
            if not isinstance(player, dict):
                continue
            identifier = team_id(player)
            if identifier is None:
                continue
            candidate = metadata_names.get(identifier) or str(player.get("team_name") or identifier)
            observed.setdefault(identifier, candidate)

    cleaned = {identifier: _TRAILING_NUMBER.sub("", name) for identifier, name in observed.items()}
    base_counts = Counter(cleaned.values())
    return {
        identifier: (
            cleaned[identifier]
            if cleaned[identifier] != observed[identifier] and base_counts[cleaned[identifier]] == 1
            else observed[identifier]
        )
        for identifier in sorted(observed)
    }