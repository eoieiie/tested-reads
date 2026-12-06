"""Rank repeatable player tendencies for coach-facing summaries."""

from __future__ import annotations

from typing import Any


def rank_habits(
    cards: dict[tuple[str, str, str, str], dict[str, Any]],
    holdout_by_card: dict[tuple[str, str, str, str], dict[str, Any]],
    top: int = 5,
) -> list[dict[str, Any]]:
    """Rank each player's most-played-agent card by tendency and hold rate."""
    if top < 0:
        raise ValueError("top must not be negative")
    ranked: list[tuple[float, dict[str, Any]]] = []
    dominant_cards: dict[tuple[str, str, str], tuple[str, str, str, str]] = {}
    for key, card in cards.items():
        player_key = key[:3]
        current_key = dominant_cards.get(player_key)
        if current_key is None or (-int(card.get("n", 0)), key[3]) < (
            -int(cards[current_key].get("n", 0)),
            current_key[3],
        ):
            dominant_cards[player_key] = key

    for key in dominant_cards.values():
        card = cards[key]
        if card.get("n", 0) < 10:
            continue
        held = holdout_by_card.get(key, {})
        test_n = int(held.get("test_n", 0))
        test_hits = int(held.get("test_hits", 0))
        share = float(card.get("share", 0.0))
        held_rate = test_hits / test_n if test_n >= 5 else share - 0.05
        score = share * held_rate
        if share >= 0.70:
            label = "Strong"
        elif share >= 0.55:
            label = "Lean"
        else:
            label = "Changes often"
        zone = card.get("top_zone")
        league_zones = held.get("habit_league_zones", held.get("league_zones", {}))
        league_n = sum(league_zones.values()) if isinstance(league_zones, dict) else 0
        if league_n:
            league_share = league_zones.get(zone, 0) / league_n
            league_k = int(league_zones.get(zone, 0))
        else:
            league_share = float(held.get("league_share", 0.0))
            league_k = 0
        item = {
            "player": card.get("name", ""),
            "team": card.get("team", key[0]),
            "map": card.get("map", key[1]),
            "agent": card.get("agent", key[3]),
            "zone": zone,
            "k": card.get("zones", {}).get(zone, 0),
            "n": card["n"],
            "share": share,
            "label": label,
            "held_k": test_hits,
            "held_n": test_n,
            "vs_league_pp": round(100 * (share - league_share), 1),
            "league_k": league_k,
            "league_n": league_n,
            "baseline": "available" if league_n >= 20 and league_k > 0 else "insufficient",
        }
        ranked.append((score, item))
    ranked.sort(
        key=lambda entry: (
            -entry[0],
            -entry[1]["share"],
            str(entry[1]["team"]),
            str(entry[1]["map"]),
            str(entry[1]["player"]),
            str(entry[1]["agent"]),
        )
    )
    return [item for _, item in ranked[:top]]


def rank_habits_by_team_map(
    cards: dict[tuple[str, str, str, str], dict[str, Any]],
    holdout_by_card: dict[tuple[str, str, str, str], dict[str, Any]],
    top: int = 5,
) -> tuple[list[dict[str, Any]], int]:
    """Return each team-map's top habits and count maps with a Strong habit."""
    if top < 0:
        raise ValueError("top must not be negative")
    grouped: dict[tuple[str, str], dict[tuple[str, str, str, str], dict[str, Any]]] = {}
    for key, card in cards.items():
        pair = (str(card.get("team", key[0])), str(card.get("map", key[1])))
        grouped.setdefault(pair, {})[key] = card

    results: list[dict[str, Any]] = []
    strong_maps = 0
    for pair in sorted(grouped):
        team_cards = grouped[pair]
        ranked = rank_habits(team_cards, holdout_by_card, top=len(team_cards))
        if any(item["label"] == "Strong" for item in ranked):
            strong_maps += 1
        results.extend(ranked[:top])
    return results, strong_maps