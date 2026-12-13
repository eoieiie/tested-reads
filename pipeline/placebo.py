"""Evaluate team-signal placebos against unchanged league baselines."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from typing import Any

from pipeline.candidates import (
    MIN_WEAK_SITUATION_ROUNDS,
    _Unit,
    _make_units,
    _percentile,
    _site_counts,
    _resolve_winners,
    _situation_records,
    _team_sides,
    _thin_prediction,
    _top,
    _utility_spots,
)
from pipeline.candidates2 import _BUY_CLASSES, _buy_types, _score as _score_new_feature
from pipeline.chronology import game_order, game_precedes_test, parse_scheduled_start
from pipeline.history import select_team_history, validate_history

MIN_TRAIN_ROUNDS = MIN_WEAK_SITUATION_ROUNDS
_NEW_FEATURES = ("p_att", "p_def", "p_util", "s", "q", "x")
_FEATURES = ("a40", "c", "f", *_NEW_FEATURES)


def _before_test_game(
    round_data: dict[str, Any],
    unit: _Unit,
    series_starts: dict[str, Any],
    game_orders: dict[tuple[str, str], tuple[int, int, str]],
) -> bool:
    """Return whether a round belongs to a game strictly before the holdout."""
    game = (
        str(round_data.get("series_id", "")),
        str(round_data.get("game_id", round_data.get("game_index", ""))),
    )
    return game_precedes_test(game, unit.test_game, series_starts, game_orders)


def _eligible_source_teams(
    rounds: list[dict[str, Any]],
    unit: _Unit,
    *,
    feature: str | None = None,
    history: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Return other same-group teams with enough dated pre-test feature training."""
    if history is not None:
        history = validate_history(history)
    series_starts: dict[str, Any] = {}
    game_orders: dict[tuple[str, str], tuple[int, int, str]] = {}
    for row in rounds + unit.test:
        series = str(row.get("series_id", ""))
        start = parse_scheduled_start(row.get("scheduled_start"))
        if start is not None and (series not in series_starts or start < series_starts[series]):
            series_starts[series] = start
        game = (series, str(row.get("game_id", row.get("game_index", ""))))
        order = game_order(row)
        game_orders[game] = min(game_orders.get(game, order), order)

    training: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    test_start = parse_scheduled_start(unit.test[0].get("scheduled_start")) if unit.test else None
    for row in rounds:
        if str(row.get("map", "")).lower() != unit.map_name:
            continue
        if history is None:
            if not _before_test_game(row, unit, series_starts, game_orders):
                continue
        else:
            row_start = parse_scheduled_start(row.get("scheduled_start"))
            if test_start is None or row_start is None or row_start >= test_start:
                continue
        for team in _team_sides(row):
            if team != unit.team:
                training[team].append(row)
    if history is not None and test_start is not None:
        for team in list(training):
            selected = {
                str(row.get("series_id", ""))
                for row in select_team_history(rounds, team, test_start.isoformat(), history)
            }
            training[team] = [row for row in training[team] if str(row.get("series_id", "")) in selected]
    eligible = {
        team: rows
        for team, rows in training.items()
        if len(rows) >= MIN_TRAIN_ROUNDS
    }
    if feature == "f":
        evaluable: dict[str, list[dict[str, Any]]] = {}
        league = unit.league_before_test or unit.league
        for team, rows in eligible.items():
            situation = _weakest_situation(rows, team, league)
            if situation is not None and any(
                situation in _situation_records(test_row, unit.team) for test_row in unit.test
            ):
                evaluable[team] = rows
        eligible = evaluable
    elif feature not in {None, "a40", "c", *_NEW_FEATURES}:
        raise ValueError(f"unsupported placebo feature: {feature}")
    return eligible


def _weakest_situation(
    train: list[dict[str, Any]], team: str, league: list[tuple[dict[str, Any], str]]
) -> str | None:
    """Select the source team's weakest supported situation against league rates."""
    train_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    league_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for row in train:
        for situation, won in _situation_records(row, team).items():
            train_counts[situation]["n"] += 1
            train_counts[situation]["k"] += won
    for row, other_team in league:
        for situation, won in _situation_records(row, other_team).items():
            league_counts[situation]["n"] += 1
            league_counts[situation]["k"] += won
    eligible = [
        situation
        for situation, counts in train_counts.items()
        if counts["n"] >= MIN_TRAIN_ROUNDS
        and league_counts[situation]["n"] >= MIN_TRAIN_ROUNDS
    ]
    if not eligible:
        return None
    return min(
        eligible,
        key=lambda situation: (
            train_counts[situation]["k"] / train_counts[situation]["n"]
            - league_counts[situation]["k"] / league_counts[situation]["n"],
            situation,
        ),
    )


def _score_feature(
    feature: str,
    unit: _Unit,
    source_team: str,
    source_train: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    buy_types: dict[str, dict[tuple[str, str, int], str]] | None = None,
) -> dict[str, int]:
    """Score one alternate-team model on the target unit's held-out rounds."""
    if feature not in _FEATURES:
        raise ValueError(f"unsupported placebo feature: {feature}")
    if feature in _NEW_FEATURES:
        return _score_new_feature(
            feature,
            unit,
            source_team,
            source_train,
            zones,
            callouts,
            buy_types if buy_types is not None else _buy_types(unit.train + source_train + unit.test),
        )
    if feature == "a40":
        league = [
            (row, team)
            for row, team in unit.league
            if _team_sides(row).get(team) == "defender"
        ]
        source = [
            (row, source_team)
            for row in source_train
            if _team_sides(row).get(source_team) == "defender"
        ]
        test = [
            (row, unit.team)
            for row in unit.test
            if _team_sides(row).get(unit.team) == "defender"
        ]
        baseline = _thin_prediction(league, zones, "t40")
        model = _thin_prediction(source, zones, "t40") or baseline
        baseline_n = _site_counts(league, zones, "t40")[1]
        model_k = baseline_k = n = 0
        if baseline is not None and model is not None:
            for row, team in test:
                actual_counts, _ = _site_counts([(row, team)], zones, "t40")
                if not actual_counts:
                    continue
                actual = min(actual_counts, key=lambda site: (actual_counts[site], site))
                model_k += model == actual
                baseline_k += baseline == actual
                n += 1
        return {
            "model_k": model_k,
            "model_n": n,
            "base_k": baseline_k,
            "base_n": n,
            "baseline_n": baseline_n,
        }

    if feature == "c":
        league_observations = _utility_spots(unit.league, callouts)
        source_observations = _utility_spots(
            [(row, source_team) for row in source_train], callouts
        )
        league_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
        source_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
        for _player, agent, ability, spot in league_observations:
            league_counts[(agent, ability)][spot] += 1
        for _player, agent, ability, spot in source_observations:
            source_counts[(agent, ability)][spot] += 1
        model_k = baseline_k = n = 0
        for row in unit.test:
            for _player, agent, ability, spot in _utility_spots([(row, unit.team)], callouts):
                key = (agent, ability)
                base_prediction = _top(league_counts[key])
                if not base_prediction:
                    continue
                personal = source_counts[key]
                model_prediction = _top(personal) if sum(personal.values()) >= 5 else base_prediction
                model_k += bool(model_prediction and spot == model_prediction[0])
                baseline_k += spot == base_prediction[0]
                n += 1
        return {
            "model_k": model_k,
            "model_n": n,
            "base_k": baseline_k,
            "base_n": n,
            "baseline_n": len(league_observations),
        }

    league = unit.league_before_test or unit.league
    situation = _weakest_situation(source_train, source_team, league)
    if situation is None:
        return {"model_k": 0, "model_n": 0, "base_k": 0, "base_n": 0, "baseline_n": 0}
    model_k = model_n = base_k = base_n = 0
    for row in unit.test:
        outcomes = _situation_records(row, unit.team)
        if situation in outcomes:
            model_k += outcomes[situation]
            model_n += 1
    for row, team in league:
        outcomes = _situation_records(row, team)
        if situation in outcomes:
            base_k += outcomes[situation]
            base_n += 1
    return {
        "model_k": model_k,
        "model_n": model_n,
        "base_k": base_k,
        "base_n": base_n,
        "baseline_n": base_n,
    }


def _paired_interval(scores: list[dict[str, Any]], seed: int = 7, boot: int = 1_000) -> list[float | None]:
    """Bootstrap real-minus-mean-placebo rate differences by test series."""
    clusters: defaultdict[str, defaultdict[str, dict[int, dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for index, score in enumerate(scores):
        series_id = str(score.get("series_id", f"unit-{index}"))
        unit_id = str(score.get("unit_id", f"unit-{index}"))
        clusters[series_id][unit_id][int(score.get("seed", 7))] = score
    series = list(clusters.values())
    rng = random.Random(seed)
    differences: list[float] = []
    for _ in range(boot):
        selected = [unit for _ in series for unit in series[rng.randrange(len(series))].values()] if series else []
        paired_differences: list[float] = []
        seed_values = sorted({seed_value for item in selected for seed_value in item})
        for seed_value in seed_values:
            seed_rows = [
                item[seed_value]
                for item in selected
                if seed_value in item
                and int(item[seed_value]["placebo_n"]) > 0
                and int(item[seed_value]["placebo_base_n"]) > 0
            ]
            real_n = sum(int(item["real_n"]) for item in seed_rows)
            real_base_n = sum(int(item["real_base_n"]) for item in seed_rows)
            placebo_n = sum(int(item["placebo_n"]) for item in seed_rows)
            placebo_base_n = sum(int(item["placebo_base_n"]) for item in seed_rows)
            if not real_n or not real_base_n or not placebo_n or not placebo_base_n:
                continue
            real_diff = sum(int(item["real_k"]) for item in seed_rows) / real_n
            real_diff -= sum(int(item["real_base_k"]) for item in seed_rows) / real_base_n
            placebo_diff = sum(int(item["placebo_k"]) for item in seed_rows) / placebo_n
            placebo_diff -= sum(int(item["placebo_base_k"]) for item in seed_rows) / placebo_base_n
            paired_differences.append(real_diff - placebo_diff)
        if paired_differences:
            differences.append(sum(paired_differences) / len(paired_differences))
    return [_percentile(differences, 0.025), _percentile(differences, 0.975)]


def _feature_summary(
    real_scores: list[dict[str, Any]],
    placebo_by_seed: list[list[dict[str, Any]]],
    seeds: list[int],
    real_summary: dict[str, Any],
) -> dict[str, Any]:
    """Summarize real and placebo rates, differences, and paired uncertainty."""
    real_k = sum(int(item["model_k"]) for item in real_scores)
    real_n = sum(int(item["model_n"]) for item in real_scores)
    real_base_k = sum(int(item["base_k"]) for item in real_scores)
    real_base_n = sum(int(item["base_n"]) for item in real_scores)
    real_rate = real_k / real_n if real_n else None
    baseline_rate = real_base_k / real_base_n if real_base_n else None
    real_difference = (
        real_rate - baseline_rate if real_rate is not None and baseline_rate is not None else None
    )
    seed_summaries: list[dict[str, Any]] = []
    paired_samples: dict[int, list[dict[str, Any]]] = {}
    for seed, scores in zip(seeds, placebo_by_seed):
        model_k = sum(int(item["placebo_k"]) for item in scores)
        model_n = sum(int(item["placebo_n"]) for item in scores)
        base_k = sum(int(item["placebo_base_k"]) for item in scores)
        base_n = sum(int(item["placebo_base_n"]) for item in scores)
        rate = model_k / model_n if model_n else None
        base_rate = base_k / base_n if base_n else None
        difference = rate - base_rate if rate is not None and base_rate is not None else None
        seed_summaries.append({"rate": rate, "difference": difference})
        paired_samples[seed] = scores
    valid_rates = [float(item["rate"]) for item in seed_summaries if item["rate"] is not None]
    valid_differences = [
        float(item["difference"]) for item in seed_summaries if item["difference"] is not None
    ]
    mean_rate = sum(valid_rates) / len(valid_rates) if valid_rates else None
    mean_difference = sum(valid_differences) / len(valid_differences) if valid_differences else None
    interval_scores = [item for seed in seeds for item in paired_samples[seed]]
    interval = _paired_interval(interval_scores, seed=7)
    paired_differences: list[float] = []
    for seed in seeds:
        paired = [
            item
            for item in paired_samples[seed]
            if int(item["placebo_n"]) > 0 and int(item["placebo_base_n"]) > 0
        ]
        real_n = sum(int(item["real_n"]) for item in paired)
        real_base_n = sum(int(item["real_base_n"]) for item in paired)
        placebo_n = sum(int(item["placebo_n"]) for item in paired)
        placebo_base_n = sum(int(item["placebo_base_n"]) for item in paired)
        if real_n and real_base_n and placebo_n and placebo_base_n:
            paired_real_difference = sum(int(item["real_k"]) for item in paired) / real_n
            paired_real_difference -= sum(int(item["real_base_k"]) for item in paired) / real_base_n
            placebo_difference = sum(int(item["placebo_k"]) for item in paired) / placebo_n
            placebo_difference -= sum(int(item["placebo_base_k"]) for item in paired) / placebo_base_n
            paired_differences.append(paired_real_difference - placebo_difference)
    paired_real_minus_placebo = (
        sum(paired_differences) / len(paired_differences) if paired_differences else None
    )
    placebo_range = [
        _percentile(valid_differences, 0.025),
        _percentile(valid_differences, 0.975),
    ]
    return {
        "real_rate": real_rate,
        "baseline_rate": baseline_rate,
        "real_difference": real_difference,
        "real_difference_interval": [
            real_summary.get("diff_lo"),
            real_summary.get("diff_hi"),
        ],
        "placebo_mean_rate": mean_rate,
        "placebo_mean_difference": mean_difference,
        "placebo_difference_range": placebo_range,
        "real_minus_placebo_difference": (
            paired_real_minus_placebo
        ),
        "real_minus_placebo_interval": interval,
        "real_units": len(real_scores),
        "placebo_units": min(
            (
                sum(
                    int(item["placebo_n"]) > 0 and int(item["placebo_base_n"]) > 0
                    for item in scores
                )
                for scores in placebo_by_seed
            ),
            default=0,
        ),
        "placebo_valid_seeds": len(valid_differences),
        "paired_units": sum(
            item.get("seed") == 7
            and int(item["placebo_n"]) > 0
            and int(item["placebo_base_n"]) > 0
            for item in interval_scores
        ),
        "seeds": seeds,
    }


def evaluate_group(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    candidates: dict[str, dict[str, Any]],
    *,
    seeds: list[int] | None = None,
    team_names: dict[str, str] | None = None,
    history: str | None = None,
    _units: list[_Unit] | None = None,
    _source_rounds: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run seeded same-group team placebos for a competition group."""
    seed_values = list(range(20)) if seeds is None else list(seeds)
    resolved_rounds = _resolve_winners(rounds)
    units = _units if _units is not None else _make_units(resolved_rounds, history=history)
    source_rounds = resolved_rounds if _source_rounds is None else _source_rounds
    buy_types = _buy_types(resolved_rounds)
    names = team_names or {}
    candidate_rows = {
        feature: {
            (str(item.get("team", "")), str(item.get("map", ""))): item
            for item in candidates.get(feature, {}).get("by_unit", [])
        }
        for feature in _FEATURES
    }
    eligible = {
        id(unit): _eligible_source_teams(source_rounds, unit, history=history)
        for unit in units
    }
    f_eligible = {
        id(unit): _eligible_source_teams(
            source_rounds, unit, feature="f", history=history
        )
        for unit in units
    }
    output: dict[str, Any] = {"features": {}}
    for feature in _FEATURES:
        real_scores: list[dict[str, Any]] = []
        placebo_by_seed: list[list[dict[str, Any]]] = []
        class_real_scores: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        class_placebo_by_seed: defaultdict[str, list[list[dict[str, Any]]]] = defaultdict(list)
        for unit in units:
            name = names.get(unit.team, unit.team)
            score = candidate_rows[feature].get((name, unit.map_name))
            if score is not None:
                real_scores.append({**score, "series_id": unit.test_game[0]})
                if feature == "s":
                    for buy_class in _BUY_CLASSES:
                        counts = score.get("by_class", {}).get(
                            buy_class,
                            {"model_k": 0, "model_n": 0, "base_k": 0, "base_n": 0},
                        )
                        class_real_scores[buy_class].append(
                            {
                                **counts,
                                "team": unit.team,
                                "map": unit.map_name,
                                "series_id": unit.test_game[0],
                            }
                        )
        for seed in seed_values:
            rng = random.Random(seed)
            seed_scores: list[dict[str, Any]] = []
            class_seed_scores: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
            for unit in units:
                sources = f_eligible[id(unit)] if feature == "f" else eligible[id(unit)]
                if not sources:
                    continue
                source_team = rng.choice(sorted(sources))
                placebo = _score_feature(
                    feature,
                    unit,
                    source_team,
                    sources[source_team],
                    zones,
                    callouts,
                    buy_types=buy_types,
                )
                real = candidate_rows[feature].get(
                    (names.get(unit.team, unit.team), unit.map_name)
                )
                if real is None:
                    continue
                seed_scores.append(
                    {
                        "series_id": unit.test_game[0],
                        "unit_id": f"{unit.team}\0{unit.map_name}",
                        "real_k": int(real.get("model_k", 0)),
                        "real_n": int(real.get("model_n", 0)),
                        "real_base_k": int(real.get("base_k", 0)),
                        "real_base_n": int(real.get("base_n", 0)),
                        "placebo_k": placebo["model_k"],
                        "placebo_n": placebo["model_n"],
                        "placebo_base_k": placebo["base_k"],
                        "placebo_base_n": placebo["base_n"],
                        "seed": seed,
                    }
                )
                if feature == "s":
                    for buy_class in _BUY_CLASSES:
                        real_class = real.get("by_class", {}).get(
                            buy_class,
                            {"model_k": 0, "model_n": 0, "base_k": 0, "base_n": 0},
                        )
                        placebo_class = placebo.get("by_class", {}).get(
                            buy_class,
                            {"model_k": 0, "model_n": 0, "base_k": 0, "base_n": 0},
                        )
                        class_seed_scores[buy_class].append(
                            {
                                "series_id": unit.test_game[0],
                                "unit_id": f"{unit.team}\0{unit.map_name}",
                                "real_k": int(real_class.get("model_k", 0)),
                                "real_n": int(real_class.get("model_n", 0)),
                                "real_base_k": int(real_class.get("base_k", 0)),
                                "real_base_n": int(real_class.get("base_n", 0)),
                                "placebo_k": int(placebo_class.get("model_k", 0)),
                                "placebo_n": int(placebo_class.get("model_n", 0)),
                                "placebo_base_k": int(placebo_class.get("base_k", 0)),
                                "placebo_base_n": int(placebo_class.get("base_n", 0)),
                                "seed": seed,
                            }
                        )
            placebo_by_seed.append(seed_scores)
            if feature == "s":
                for buy_class in _BUY_CLASSES:
                    class_placebo_by_seed[buy_class].append(class_seed_scores[buy_class])
        feature_summary = _feature_summary(
            real_scores,
            placebo_by_seed,
            seed_values,
            candidates.get(feature, {}),
        )
        if feature == "s":
            feature_summary["classes"] = {
                buy_class: _feature_summary(
                    class_real_scores[buy_class],
                    class_placebo_by_seed[buy_class],
                    seed_values,
                    candidates.get("s", {}).get("classes", {}).get(buy_class, {}),
                )
                for buy_class in _BUY_CLASSES
            }
        output["features"][feature] = feature_summary
    return output