"""Render the README headline result from the public index."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]


def render_numbers(index: dict[str, Any]) -> str:
    """Return the headline result, conditional team-specific sentence, and method."""
    headline = index["headline"]

    def format_difference(value: float) -> str:
        """Format a measured rate difference as percentage points."""
        return f"{value * 100:+.1f} pp"

    def format_interval(values: list[float]) -> str:
        """Format the measured difference interval in percentage points."""
        return f"{format_difference(values[0])} to {format_difference(values[1])}"

    vct = headline["vct"]
    gc = headline["gc"]
    lines = [
        index["method"],
        "Prediction test without public-card selection thresholds: utility reads from earlier matches held in each team's latest match more often than a league baseline: "
        f"{format_difference(vct['difference'])} in VCT (95% CI {format_interval(vct['difference_interval'])}), "
        f"{format_difference(gc['difference'])} in Game Changers (95% CI {format_interval(gc['difference_interval'])}).",
    ]
    card_results: list[str] = []
    for group, label in (("vct", "VCT"), ("gc", "Game Changers")):
        result = index.get("public_card_test", {}).get(group, {})
        interval = result.get("difference_interval", [None, None])
        hit, baseline = result.get("hit_rate"), result.get("baseline_rate")
        if (isinstance(hit, (int, float)) and isinstance(baseline, (int, float))
                and hit > baseline and isinstance(interval[0], (int, float)) and interval[0] > 0):
            card_results.append(
                f"{label}: {result['cards']:,} cards, {result['rounds']:,} rounds (card-rounds), "
                f"{hit * 100:.1f}% hit rate versus {baseline * 100:.1f}% league baseline, "
                f"{format_difference(result['difference'])} (95% CI {format_interval(interval)})"
            )
    if card_results:
        lines.append(
            "Public-card test of selected cards on eligible casts in the latest match "
            "(series-cluster bootstrap intervals): " + "; ".join(card_results) + "."
        )
    team_specific = index.get("team_specific_headline", {})
    if team_specific.get("vct") is True and team_specific.get("gc") is True:
        lines.append(
            "Other-team check: They are specific to the team: with another team's history in place of theirs, "
            "the hit rate falls below the league baseline."
        )
    return "\n\n".join(lines)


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