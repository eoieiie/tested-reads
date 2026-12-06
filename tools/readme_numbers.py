"""Render the README validation and team-specific numbers from the public index."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_GROUPS = (("vct", "VCT"), ("gc", "Game Changers"))
_SIGNALS = (("a40", "Attack plan (0:40)"), ("c", "Utility"), ("f", "Weak spots"))


def render_numbers(index: dict[str, Any]) -> str:
    """Return Markdown held-out and team-specific results from an exported index."""
    validation = index.get("validation", {})
    coverage = index.get("event_coverage", {})
    lines: list[str] = []
    for group, group_label in _GROUPS:
        group_coverage = coverage.get(group, {})
        events = [str(event) for event in group_coverage.get("events", []) if event]
        event_text = (
            f"{', '.join(events[:-1])} and {events[-1]}"
            if len(events) > 1
            else events[0] if events else "Event coverage unavailable"
        )
        period = group_coverage.get("data_period") or {}
        start = period.get("start")
        end = period.get("end")
        period_text = f"{start} to {end}" if start and end and start != end else str(start or end or "Period not available")
        lines.append(f"{group_label}: {event_text} ({period_text})")
    lines.extend(("", "| Group | Signal | Held-out edge vs league (95% interval) | Placebo check |", "| --- | --- | --- | --- |"))
    passed_by_signal: dict[str, list[str]] = {feature: [] for feature, _label in _SIGNALS}
    not_passed_by_signal: dict[str, list[str]] = {feature: [] for feature, _label in _SIGNALS}
    placebo_lines: list[str] = []

    for group, group_label in _GROUPS:
        group_data = validation.get(group, {})
        features = group_data.get("features", {})
        for feature, label in _SIGNALS:
            metric = features.get(feature, {})
            model_rate = metric.get("model_rate")
            baseline_rate = metric.get("baseline_rate")
            if isinstance(model_rate, (int, float)) and isinstance(baseline_rate, (int, float)):
                sample_n = metric.get("n")
                sample_text = f"{sample_n:,}" if isinstance(sample_n, int) else "—"
                interval = metric.get("difference_interval", [None, None])
                if isinstance(interval, list) and len(interval) == 2 and all(isinstance(value, (int, float)) for value in interval):
                    interval_text = f" [{interval[0] * 100:+.1f}, {interval[1] * 100:+.1f} pp]"
                else:
                    interval_text = " [interval not available]"
                held_out = f"{(model_rate - baseline_rate) * 100:+.1f} pp{interval_text} ({model_rate * 100:.1f}% vs {baseline_rate * 100:.1f}%, n={sample_text})"
            else:
                held_out = "Not available"

            team_specific = metric.get("team_specific")
            status = "Passed" if team_specific is True else "Not passed" if team_specific is False else "Not available"
            if team_specific is True:
                passed_by_signal[feature].append(group_label)
            elif team_specific is False:
                not_passed_by_signal[feature].append(group_label)
            lines.append(f"| {group_label} | {label} | {held_out} | {status} |")

        utility_check = features.get("c", {}).get("team_specific_check", {})
        placebo_rate = utility_check.get("placebo_rate")
        league_rate = utility_check.get("league_rate")
        if isinstance(placebo_rate, (int, float)) and isinstance(league_rate, (int, float)):
            if placebo_rate < league_rate:
                sentence = (
                    "With another team's history, utility predictions do worse than the league average "
                    f"({placebo_rate * 100:.1f}% vs {league_rate * 100:.1f}%), so the gap to the placebo is "
                    "larger than the edge over the league; we report the edge over the league."
                )
            else:
                sentence = (
                    "With another team's history, utility predictions do not do worse than the league average "
                    f"({placebo_rate * 100:.1f}% vs {league_rate * 100:.1f}%); we report the edge over the league."
                )
            placebo_lines.append(f"{group_label}: {sentence}")

    if placebo_lines:
        lines.extend(("", *placebo_lines))
    labels = dict(_SIGNALS)
    passed = "; ".join(
        f"{labels[feature]} ({', '.join(groups)})"
        for feature, _label in _SIGNALS
        if (groups := passed_by_signal[feature])
    ) or "none"
    not_passed = "; ".join(
        f"{labels[feature]} ({', '.join(groups)})"
        for feature, _label in _SIGNALS
        if (groups := not_passed_by_signal[feature])
    ) or "none"
    lines.extend(("", f"Team-specific check passed: {passed}. Not passed: {not_passed}."))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Print the generated README table, optionally from a supplied index path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=_ROOT / "web" / "public" / "data" / "index.json")
    arguments = parser.parse_args(argv)
    index = json.loads(arguments.index.read_text(encoding="utf-8"))
    print(render_numbers(index))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())