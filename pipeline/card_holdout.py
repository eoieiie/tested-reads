"""Evaluate the actual public utility-card selection on future matches."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
from typing import Any

from pipeline.candidates import _game_key, _make_units, _resolve_winners, _team_sides, evaluate_all
from pipeline.candidates2 import evaluate_candidates2
from pipeline.chronology import game_order, parse_scheduled_start
from pipeline.history import select_team_history, team_map_history_rounds, validate_history
from pipeline.holdout import _cluster_bootstrap_intervals
from pipeline.jobs.candidates_job import _validation_group
from pipeline.jobs.placebo_job import _apply_team_specific
from pipeline.placebo import evaluate_group
from pipeline.recommend import _utility_casts, wilson
from pipeline.selection import build_reads, select_today
from pipeline.team_names import team_id


def _select_cards(
    training: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    team: str,
    map_name: str,
    zones: dict[str, dict[str, Any]],
    validation: dict[str, Any] | None,
    *, other_training: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply exactly the public card and top-three selection rules to training."""
    validation = validation if validation is not None else {"passed": ["c"], "use_today_features": ["c"]}
    cache = {
        (team, name): build_reads(rows, zones, callouts, team, name, validation, include_player_id=True)
        for name, rows in {**(other_training or {}), map_name: training}.items()
    }
    return cache[(team, map_name)]["utility_cards"], select_today(
        cache, team, map_name, set(validation.get("use_today_features", [])),
    )


def evaluate_game(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    team: str,
    map_name: str,
    game: tuple[str, str],
    history: str,
    *,
    zones: dict[str, dict[str, Any]] | None = None,
    validation: dict[str, Any] | None = None,
    _details: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Select public cards before a specified game and score its eligible casts."""
    validate_history(history)
    test_rows = [row for row in rounds if (
        str(row.get("series_id", "")), str(row.get("game_id", row.get("game_index", "")))
    ) == game and str(row.get("map", "")).lower() == map_name]
    starts = [parse_scheduled_start(row.get("scheduled_start")) for row in test_rows]
    starts = [start for start in starts if start is not None]
    if not starts:
        return []
    cutoff = min(starts).isoformat()
    prior = [row for row in rounds if (start := parse_scheduled_start(row.get("scheduled_start"))) is not None
             and start < min(starts)]
    training = team_map_history_rounds(prior, team, map_name, cutoff, history)
    other_maps = {
        str(row.get("map", "")).lower() for row in prior
        if row.get("map") and team in _team_sides(row)
    } - {map_name}
    other_training = {name: team_map_history_rounds(prior, team, name, cutoff, history) for name in other_maps}
    cards, selected = _select_cards(training, callouts, team, map_name, zones or {}, validation, other_training=other_training)
    selected_ids = {id(item) for item in selected}
    if _details is not None:
        _details["selected"] = selected
    casts = _utility_casts(test_rows, callouts, map_name)
    results = []
    for card in cards:
        if card["passes"] is not True:
            continue
        matching = [(row, spot) for row, cast_team, player_id, _, agent, ability, spot, _ in casts
                    if cast_team == team and player_id == card["player_id"]
                    and agent == card["agent"] and ability == card["ability"]]
        spots = [spot for _, spot in matching]
        results.append({"hits": spots.count(card["spot"]), "rounds": len(spots),
                        "league_rate": card["league_k"] / card["league_n"],
                        "use_today": id(card) in selected_ids,
                        "round_keys": [(str(row.get("series_id", "")), str(row.get("game_id", row.get("game_index", ""))),
                                        row.get("round_number")) for row, _ in matching]})
    return results


def evaluate(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    history: str,
    boot: int = 1_000,
    seed: int = 7,
    *,
    zones: dict[str, dict[str, Any]] | None = None,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pool held-out card-round outcomes and bootstrap series-level differences."""
    validate_history(history)
    if boot < 1:
        raise ValueError("boot must be positive")
    games: dict[tuple[str, str], tuple[Any, tuple[int, int, str], tuple[str, str]]] = {}
    for row in rounds:
        map_name = str(row.get("map", "")).lower()
        start = parse_scheduled_start(row.get("scheduled_start"))
        players = row.get("players", {})
        if start is None or not isinstance(players, dict):
            continue
        game = (str(row.get("series_id", "")), str(row.get("game_id", row.get("game_index", ""))))
        if not all(game):
            continue
        for team in {team_id(player) for player in players.values() if isinstance(player, dict)} - {None}:
            key = (team, map_name)
            candidate = (start, game_order(row), game)
            if key not in games or candidate > games[key]:
                games[key] = candidate
    scores: dict[str, defaultdict[str, dict[str, Any]]] = {
        name: defaultdict(lambda: {"card_hits": 0, "card_n": 0, "agent_hits": 0.0, "agent_n": 0})
        for name in ("all", "use_today")
    }
    counts = {name: {"cards": 0, "selected_cards": 0} for name in scores}
    unique_rounds: dict[str, set[tuple[Any, ...]]] = {name: set() for name in scores}
    matches: dict[str, set[tuple[str, str]]] = {name: set() for name in scores}
    kinds: Counter[str] = Counter(dict.fromkeys(("utility_on_map", "utility_other_map", "attack_plan", "weak_spot", "other"), 0))
    for (team, map_name), (_, _, game) in sorted(games.items()):
        details: dict[str, Any] = {}
        results = evaluate_game(rounds, callouts, team, map_name, game, history, zones=zones, validation=validation, _details=details)
        for item in details.get("selected", []):
            kind = item.get("kind")
            if kind == "utility":
                kind = "utility_other_map" if item.get("scope") == "other_map" else "utility_on_map"
            elif kind not in {"attack_plan", "weak_spot"}:
                kind = "other"
            kinds[kind] += 1
        for result in results:
            for name in ("all", "use_today"):
                if name == "use_today" and not result["use_today"]:
                    continue
                counts[name]["selected_cards"] += 1
                if not result["rounds"]:
                    continue
                counts[name]["cards"] += 1
                unique_rounds[name].update(result["round_keys"])
                matches[name].add(game)
                score = scores[name][game[0]]
                score["card_hits"] += result["hits"]
                score["card_n"] += result["rounds"]
                score["agent_hits"] += result["league_rate"] * result["rounds"]
                score["agent_n"] += result["rounds"]
    summaries = {}
    for name in scores:
        n = sum(score["card_n"] for score in scores[name].values())
        hit_rate = sum(score["card_hits"] for score in scores[name].values()) / n if n else None
        baseline_rate = sum(score["agent_hits"] for score in scores[name].values()) / n if n else None
        intervals = _cluster_bootstrap_intervals(dict(scores[name]), boot, seed)
        summaries[name] = {**counts[name], "excluded_no_casts": counts[name]["selected_cards"] - counts[name]["cards"],
                           "rounds": n, "card_rounds": n, "unique_rounds": len(unique_rounds[name]),
                           "matches": len(matches[name]), "team_maps": len(games),
                           "use_today_reads": sum(kinds.values()), "use_today_by_kind": dict(kinds),
                           "hit_rate": hit_rate, "baseline_rate": baseline_rate,
                           "difference": hit_rate - baseline_rate if n else None,
                           "difference_interval": [intervals["diff_lo"], intervals["diff_hi"]]}
    return {**summaries["all"], "use_today": summaries["use_today"]}


def split_blocks(
    rounds: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], int]:
    """Split whole series into three ordered UTC-date blocks, excluding ambiguous dates."""
    dates: defaultdict[str, set[Any]] = defaultdict(set)
    for row in rounds:
        series = str(row.get("series_id", ""))
        start = parse_scheduled_start(row.get("scheduled_start"))
        dates[series].add(start.date() if start is not None else None)
    valid = {
        series: next(iter(values)) for series, values in dates.items()
        if series and len(values) == 1 and None not in values
    }
    ordered = sorted(set(valid.values()))
    blocks: dict[str, list[dict[str, Any]]] = {name: [] for name in ("build", "select", "final")}
    excluded = sum(str(row.get("series_id", "")) not in valid for row in rounds)
    if len(ordered) < 3:
        return blocks, excluded
    boundaries = (len(ordered) // 3, 2 * len(ordered) // 3)
    date_blocks = (ordered[:boundaries[0]], ordered[boundaries[0]:boundaries[1]], ordered[boundaries[1]:])
    for name, days in zip(blocks, date_blocks):
        blocks[name] = [row for row in rounds if valid.get(str(row.get("series_id", ""))) in days]
    return blocks, excluded


def _nested_validation(
    prior: list[dict[str, Any]],
    build_series: set[str],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    history: str | None,
) -> dict[str, Any]:
    """Apply public validation and placebo gates with build-only model training."""
    build = _resolve_winners([row for row in prior if str(row.get("series_id", "")) in build_series])
    units = []
    for unit in _make_units(prior, history=history):
        if unit.test_game[0] in build_series:
            continue
        train = [row for row in unit.train if _game_key(row)[0] in build_series]
        if history is not None:
            test_start = min(parse_scheduled_start(row.get("scheduled_start")) for row in unit.test)
            train = [row for row in select_team_history(build, unit.team, test_start.isoformat(), history)
                     if str(row.get("map", "")).lower() == unit.map_name and unit.team in _team_sides(row)]
        units.append(replace(
            unit,
            train=train,
            league=[pair for pair in unit.league if _game_key(pair[0])[0] in build_series],
            league_before_test=[pair for pair in unit.league_before_test or [] if _game_key(pair[0])[0] in build_series],
        ))
    candidates = evaluate_all(prior, zones, callouts, _units=units)
    candidates.update(evaluate_candidates2(prior, zones, callouts, _units=units))
    validation = _validation_group(candidates)
    placebo = evaluate_group(prior, zones, callouts, candidates, history=history, _units=units, _source_rounds=build)
    grouped = {"group": validation}
    _apply_team_specific(grouped, {"group": placebo})
    return validation


def evaluate_nested(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    history: str,
    *,
    zones: dict[str, dict[str, Any]] | None = None,
    validation_history: str | None = None,
) -> dict[str, Any]:
    """Freeze build/select choices and compare card and league outcomes on final dates."""
    validate_history(history)
    blocks, excluded = split_blocks(rounds)
    block_counts = {
        name: {"rounds": len(rows), "matches": len({str(row.get("series_id", "")) for row in rows})}
        for name, rows in blocks.items()
    }
    output: dict[str, Any] = {
        "blocks": block_counts, "excluded_undated_rounds": excluded,
        "selected_features": [], "selected_cards": 0, "cards": 0, "card_rounds": 0,
        "card": {"k": 0, "n": 0, "rate": None, "interval": [None, None]},
        "league": {"k": 0, "n": 0, "rate": None, "interval": [None, None]},
        "difference": None,
        "final_feature_family": ["c"], "holm_family_size": 1,
        "holm_note": "Only utility feature c is evaluated on the final block per group (Holm family size 1). If more features are tested, adjust their p-values with Holm; no significance test is claimed here. Wilson intervals are descriptive and observations may repeat across cards.",
        "status": "insufficient_dates",
    }
    if not all(blocks.values()):
        return output
    prior = blocks["build"] + blocks["select"]
    build_series = {str(row.get("series_id", "")) for row in blocks["build"]}
    validation = _nested_validation(prior, build_series, zones or {}, callouts, validation_history)
    output["selected_features"] = sorted(validation.get("use_today_features", []))
    output["status"] = "evaluated"
    cutoff = min(parse_scheduled_start(row["scheduled_start"]) for row in blocks["final"])
    targets = {
        (team, str(row.get("map", "")).lower())
        for row in blocks["final"] for team in _team_sides(row)
        if row.get("map")
    }
    frozen = []
    for team, map_name in sorted(targets):
        training = team_map_history_rounds(prior, team, map_name, cutoff.isoformat(), history)
        cards, selected = _select_cards(training, callouts, team, map_name, zones or {}, validation)
        frozen.extend((team, map_name, card) for card in cards if any(card is item for item in selected))
    output["selected_cards"] = len(frozen)
    casts_by_map = {
        map_name: _utility_casts(
            [row for row in blocks["final"] if str(row.get("map", "")).lower() == map_name],
            callouts, map_name,
        )
        for _, map_name, _ in frozen
    }
    for team, map_name, card in frozen:
        own = [spot for _, cast_team, player, _, agent, ability, spot, _ in casts_by_map[map_name]
               if cast_team == team and player == card["player_id"]
               and agent == card["agent"] and ability == card["ability"]]
        if not own:
            continue
        league = [spot for _, cast_team, _, _, agent, ability, spot, _ in casts_by_map[map_name]
                  if cast_team != team and agent == card["agent"] and ability == card["ability"]]
        output["cards"] += 1
        for key, spots in (("card", own), ("league", league)):
            output[key]["k"] += spots.count(card["spot"])
            output[key]["n"] += len(spots)
    output["card_rounds"] = output["card"]["n"]
    for key in ("card", "league"):
        counts = output[key]
        if counts["n"]:
            counts["rate"] = counts["k"] / counts["n"]
            counts["interval"] = list(wilson(counts["k"], counts["n"]))
    if output["card"]["rate"] is not None and output["league"]["rate"] is not None:
        output["difference"] = output["card"]["rate"] - output["league"]["rate"]
    return output