"""Render the README headline result from the public index."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]


def render_numbers(index: dict[str, Any]) -> str:
    """Return the method and eligible, statistically supported headline results."""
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
    first_screen_results: list[str] = []
    for group, label in (("vct", "VCT"), ("gc", "Game Changers")):
        group_result = index.get("public_card_test", {}).get(group, {})
        for result, output, card_label in (
            (group_result, card_results, "selected"),
            (group_result.get("use_today", {}), first_screen_results, "first-screen"),
        ):
            interval = result.get("difference_interval", [None, None])
            hit, baseline = result.get("hit_rate"), result.get("baseline_rate")
            if not (isinstance(hit, (int, float)) and isinstance(baseline, (int, float))
                    and hit > baseline and isinstance(interval[0], (int, float)) and interval[0] > 0
                    and isinstance(interval[1], (int, float)) and isinstance(result.get("difference"), (int, float))):
                continue
            rates = (f"{hit * 100:.1f}% versus {baseline * 100:.1f}% league baseline, "
                     f"{format_difference(result['difference'])} (95% CI {format_interval(interval)})")
            selected = result.get("selected_cards")
            if selected is None and isinstance(result.get("excluded_no_casts"), int):
                selected = result["cards"] + result["excluded_no_casts"]
            eligible = (f"; {result['cards']:,} of {selected:,} {card_label} cards had an eligible cast in the latest match"
                        if isinstance(selected, int) else "")
            if card_label == "selected":
                output.append(f"{label}: {result['cards']:,} cards, {result['rounds']:,} rounds (card-rounds), "
                              f"{hit * 100:.1f}% hit rate versus {baseline * 100:.1f}% league baseline, "
                              f"{format_difference(result['difference'])} (95% CI {format_interval(interval)}){eligible}")
            else:
                output.append(f"{label}: {rates}{eligible}")
    if card_results:
        lines.append(
            "Public-card test of selected cards on eligible casts in the latest match "
            "(series-cluster bootstrap intervals): " + "; ".join(card_results) + "."
        )
    if first_screen_results:
        lines.append(
            "First-screen test: Use today cards picked from earlier matches held in the team's latest match: "
            + "; ".join(first_screen_results) + "."
        )
    scopes = []
    for group, label in (("vct", "VCT"), ("gc", "Game Changers")):
        all_cards = index.get("public_card_test", {}).get(group, {})
        result = all_cards.get("use_today", {})
        kinds = result.get("use_today_by_kind")
        keys = ("utility_on_map", "utility_other_map", "attack_plan", "weak_spot", "other")
        if not (isinstance(kinds, dict) and all(isinstance(kinds.get(key), int) for key in keys)
                and all(isinstance(result.get(key), int) for key in
                        ("cards", "use_today_reads", "card_rounds", "unique_rounds", "matches"))):
            continue
        scopes.append(
            f"{label}: {result['cards']:,} of {kinds['utility_on_map']:,} Use today utility read{'s' if kinds['utility_on_map'] != 1 else ''} had a cast in the held-out match "
            f"(Use today held {result['use_today_reads']:,} read{'s' if result['use_today_reads'] != 1 else ''}: "
            f"{kinds['utility_on_map']:,} utility on the map, {kinds['utility_other_map']:,} utility on another map, "
            f"{kinds['attack_plan']:,} attack plan{'s' if kinds['attack_plan'] != 1 else ''}, "
            f"{kinds['weak_spot']:,} weak spot{'s' if kinds['weak_spot'] != 1 else ''}, {kinds['other']:,} other); "
            f"{result['card_rounds']:,} card-round{'s' if result['card_rounds'] != 1 else ''} over "
            f"{result['unique_rounds']:,} distinct round{'s' if result['unique_rounds'] != 1 else ''} in "
            f"{result['matches']:,} match{'es' if result['matches'] != 1 else ''}"
        )
    if scopes:
        lines.append("Public-card test scope: Only on-map utility cast reads with a cast in the held-out match are scored; "
                     "other Use today kinds are counted, not scored. " + "; ".join(scopes) + ".")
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