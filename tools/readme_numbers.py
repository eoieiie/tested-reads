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
    lines = [
        "| Group | Signal | Held-out model vs league | Other-team history edge | Real minus other-team (95% interval) | Team-specific check |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    passed_by_signal: dict[str, list[str]] = {feature: [] for feature, _label in _SIGNALS}
    not_passed_by_signal: dict[str, list[str]] = {feature: [] for feature, _label in _SIGNALS}

    for group, group_label in _GROUPS:
        group_data = validation.get(group, {})
        features = group_data.get("features", {})
        passed_features = set(group_data.get("passed", []))
        for feature, label in _SIGNALS:
            metric = features.get(feature, {})
            check = metric.get("team_specific_check", {})
            model_rate = metric.get("model_rate")
            baseline_rate = metric.get("baseline_rate")
            if isinstance(model_rate, (int, float)) and isinstance(baseline_rate, (int, float)):
                sample_n = metric.get("n")
                sample_text = f"{sample_n:,}" if isinstance(sample_n, int) else "—"
                held_out = (
                    f"{(model_rate - baseline_rate) * 100:+.1f} pp "
                    f"({model_rate * 100:.1f}% vs {baseline_rate * 100:.1f}%, "
                    f"n={sample_text}; {'pass' if feature in passed_features else 'not passed'})"
                )
            else:
                held_out = "Not available"

            other_edge = check.get("other_team_edge")
            other_text = f"{other_edge * 100:+.1f} pp" if isinstance(other_edge, (int, float)) else "Not available"
            difference = check.get("difference")
            interval = check.get("difference_interval", [None, None])
            if isinstance(difference, (int, float)) and len(interval) == 2:
                low, high = interval
                interval_text = (
                    f" [{low * 100:+.1f}, {high * 100:+.1f} pp]"
                    if isinstance(low, (int, float)) and isinstance(high, (int, float))
                    else " [interval not available]"
                )
                difference_text = f"{difference * 100:+.1f} pp{interval_text}"
            else:
                difference_text = "Not available"

            team_specific = metric.get("team_specific")
            status = "passed" if team_specific is True else "not passed" if team_specific is False else "not available"
            if team_specific is True:
                passed_by_signal[feature].append(group_label)
            elif team_specific is False:
                not_passed_by_signal[feature].append(group_label)
            lines.append(
                f"| {group_label} | {label} | {held_out} | {other_text} | {difference_text} | {status} |"
            )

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