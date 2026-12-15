"""Score frozen Use today card rules once on the latest held-out block of match dates."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from pipeline.candidates import _team_sides
from pipeline.card_holdout import _select_cards, split_blocks
from pipeline.chronology import parse_scheduled_start
from pipeline.history import team_map_history_rounds, validate_history
from pipeline.holdout import _cluster_bootstrap_intervals
from pipeline.recommend import _utility_casts, wilson

# The rule is fixed in advance: utility feature c only, no data-driven gate.
FROZEN_VALIDATION: dict[str, Any] = {"passed": ["c"], "use_today_features": ["c"]}
LOCK_PATH = Path(__file__).resolve().parent.parent / "docs" / "frozen_final_lock.json"


def file_hashes(root: Path, files: list[str]) -> dict[str, str]:
    """Return the sha256 of each rule file relative to the repository root."""
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}


def check_lock(lock: dict[str, Any], root: Path) -> list[str]:
    """List rule files whose current content differs from the frozen lock."""
    current = file_hashes(root, sorted(lock["rule_files"]))
    return sorted(name for name, digest in current.items() if lock["rule_files"][name] != digest)


def frozen_cards(
    prior: list[dict[str, Any]],
    final: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    history: str,
    zones: dict[str, dict[str, Any]] | None = None,
) -> list[tuple[str, str, dict[str, Any]]]:
    """Pick Use today utility cards for every team-map in the final block from prior rows only."""
    validate_history(history)
    cutoff = min(parse_scheduled_start(row["scheduled_start"]) for row in final)
    targets = sorted({(team, str(row.get("map", "")).lower()) for row in final for team in _team_sides(row) if row.get("map")})
    chosen: list[tuple[str, str, dict[str, Any]]] = []
    for team, map_name in targets:
        training = team_map_history_rounds(prior, team, map_name, cutoff.isoformat(), history)
        cards, selected = _select_cards(training, callouts, team, map_name, zones or {}, FROZEN_VALIDATION)
        chosen.extend((team, map_name, card) for card in cards if any(card is item for item in selected))
    return chosen


def evaluate_frozen(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    history: str,
    *,
    zones: dict[str, dict[str, Any]] | None = None,
    boot: int = 1_000,
    seed: int = 7,
) -> dict[str, Any]:
    """Freeze cards on earlier dates and score them once on the latest third of dates."""
    blocks, excluded = split_blocks(rounds)
    prior = blocks["build"] + blocks["select"]
    final = blocks["final"]
    output: dict[str, Any] = {
        "status": "insufficient_dates", "excluded_undated_rounds": excluded,
        "prior_matches": len({str(row.get("series_id", "")) for row in prior}),
        "final_matches": len({str(row.get("series_id", "")) for row in final}),
        "final_rounds": len(final), "selected_cards": 0, "cards": 0, "team_maps": 0,
        "card": {"k": 0, "n": 0, "rate": None, "interval": [None, None]},
        "league": {"k": 0, "n": 0, "rate": None, "interval": [None, None]},
        "difference": None, "difference_interval": [None, None],
    }
    if not prior or not final:
        return output
    output["status"] = "evaluated"
    chosen = frozen_cards(prior, final, callouts, history, zones)
    output["selected_cards"] = len(chosen)
    output["team_maps"] = len({(team, map_name) for team, map_name, _ in chosen})
    casts = {map_name: _utility_casts([row for row in final if str(row.get("map", "")).lower() == map_name], callouts, map_name)
             for _, map_name, _ in chosen}
    clusters: defaultdict[str, dict[str, int]] = defaultdict(lambda: {"card_hits": 0, "card_n": 0, "agent_hits": 0, "agent_n": 0})
    for team, map_name, card in chosen:
        own = [(row, spot) for row, cast_team, player, _, agent, ability, spot, _ in casts[map_name]
               if cast_team == team and player == card["player_id"] and agent == card["agent"] and ability == card["ability"]]
        if not own:
            continue
        league = [(row, spot) for row, cast_team, _, _, agent, ability, spot, _ in casts[map_name]
                  if cast_team != team and agent == card["agent"] and ability == card["ability"]]
        output["cards"] += 1
        for key, prefix, items in (("card", "card", own), ("league", "agent", league)):
            for row, spot in items:
                hit = int(spot == card["spot"])
                output[key]["k"] += hit
                output[key]["n"] += 1
                cluster = clusters[str(row.get("series_id", ""))]
                cluster[f"{prefix}_hits"] += hit
                cluster[f"{prefix}_n"] += 1
    for key in ("card", "league"):
        counts = output[key]
        if counts["n"]:
            counts["rate"] = counts["k"] / counts["n"]
            counts["interval"] = list(wilson(counts["k"], counts["n"]))
    if output["card"]["rate"] is not None and output["league"]["rate"] is not None:
        output["difference"] = output["card"]["rate"] - output["league"]["rate"]
        intervals = _cluster_bootstrap_intervals(dict(clusters), boot=boot, seed=seed)
        output["difference_interval"] = [intervals["diff_lo"], intervals["diff_hi"]]
    return output


def load_lock(path: Path = LOCK_PATH) -> dict[str, Any]:
    """Read the frozen rule lock."""
    return json.loads(path.read_text(encoding="utf-8"))
