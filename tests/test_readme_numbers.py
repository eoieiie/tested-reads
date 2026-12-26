"""Tests for data-driven README validation numbers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline.jobs.extract_job import EXPORT_EVENT_PREFIXES
from tools.readme_numbers import main, render_numbers


def _index() -> dict[str, object]:
    """Return a fake-only public index with measured headline values."""
    return {
        "headline": {
            "vct": {
                "model_rate": 0.6,
                "league_rate": 0.4,
                "difference": 0.2,
                "difference_interval": [0.05, 0.35],
                "n": 4038,
            },
            "gc": {
                "model_rate": 0.65,
                "league_rate": 0.5,
                "difference": 0.15,
                "difference_interval": [0.04, 0.23],
                "n": 2175,
            },
        },
        "team_specific_headline": {"vct": True, "gc": True},
        "method": "Each utility read is built from earlier matches and tested on the team's latest match against a league baseline from matches before it.",
    }


def test_render_numbers_uses_index_values_and_group_labels() -> None:
    result = render_numbers(_index())

    assert "+20.0 pp in VCT (95% CI +5.0 pp to +35.0 pp)" in result
    assert "+15.0 pp in Game Changers (95% CI +4.0 pp to +23.0 pp)" in result
    assert "Other-team check: Utility reads are specific to the team: with another team's history in place of theirs" in result
    assert _index()["method"] in result
    assert "placebo" not in result.casefold()
    assert "Descriptive" not in result
    assert "Also common" not in result
    assert "Not passed" not in result and "Not built" not in result
    without_team_specific = _index()
    without_team_specific["team_specific_headline"] = {"vct": True, "gc": False}
    assert "specific to the team" not in render_numbers(without_team_specific)


def test_render_numbers_reports_public_card_scope_without_significance() -> None:
    """Show selection denominators independently of headline significance."""
    index = _index()
    result = {"cards": 7, "team_maps": 11, "use_today_reads": 15, "card_rounds": 31,
              "unique_rounds": 22, "matches": 4, "hit_rate": None, "baseline_rate": None,
              "difference_interval": [None, None], "use_today_by_kind": {
                  "utility_on_map": 10, "utility_other_map": 2, "attack_plan": 1, "weak_spot": 1, "other": 1,
              }}
    index["public_card_test"] = {"vct": {"use_today": result}}
    text = render_numbers(index)
    scope = next(line for line in text.split("\n\n") if line.startswith("Public-card test scope:"))
    assert scope == ("Public-card test scope: The card test scores Use today reads on the selected map. "
                     "VCT: 7 of 10 Use today utility reads on the map had a cast in the held-out match; "
                     "31 card-rounds over 22 distinct rounds in 4 matches.")
    assert "The card test scores Use today reads on the selected map" in text
    assert "7 of 10 Use today utility reads on the map had a cast" in text
    assert "Use today held 15 reads:" not in text
    assert "team-maps" not in text
    assert all(phrase not in text for phrase in ("counted, not scored", "on another map", "attack plan", "weak spot"))
    assert "31 card-rounds over 22 distinct rounds in 4 matches" in text
    del result["team_maps"]
    assert "Public-card test scope:" in render_numbers(index)
    del result["use_today_by_kind"]["attack_plan"]
    assert "Public-card test scope:" not in render_numbers(index)
    result["use_today_by_kind"]["attack_plan"] = 1
    del result["use_today_reads"]
    assert "Public-card test scope:" not in render_numbers(index)
    result["use_today_reads"] = 15
    del result["unique_rounds"]
    assert "Public-card test scope:" not in render_numbers(index)


def test_render_numbers_scope_singular_and_zero_counts() -> None:
    """Use singular nouns only for exactly one and retain zero counts."""
    index = _index()
    index["public_card_test"] = {"gc": {"use_today": {
        "cards": 1, "use_today_reads": 1, "card_rounds": 1, "unique_rounds": 1, "matches": 1,
        "use_today_by_kind": {"utility_on_map": 1, "utility_other_map": 0,
                              "attack_plan": 0, "weak_spot": 2, "other": 0},
    }}}
    text = render_numbers(index)
    assert "1 of 1 Use today utility read on the map had a cast" in text
    assert "Use today held 1 read:" not in text
    assert "on another map" not in text
    assert "1 card-round over 1 distinct round in 1 match" in text


def test_main_prints_markdown_from_supplied_fake_index(tmp_path: Path, capsys) -> None:
    index_path = tmp_path / "index.json"
    index_path.write_text(json.dumps(_index()), encoding="utf-8")

    assert main(["--index", str(index_path)]) == 0
    output = capsys.readouterr().out
    assert output.strip() == render_numbers(_index())
    assert "95% CI" in output
    assert "Each utility read is built from earlier matches" in output
    assert "placebo" not in output.casefold()


def test_readme_does_not_name_unused_jetbrains_tools() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")

    assert re.search(r"\b(?:PyCharm|WebStorm|Air)\b", readme, re.IGNORECASE) is None


def test_readme_event_prefixes_match_extract_export() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    event_argument = re.search(r'--events "([^"]*)"', readme)

    assert event_argument is not None
    assert tuple(event_argument.group(1).split(",")) == EXPORT_EVENT_PREFIXES


def test_public_card_sentence_is_generated_only_for_positive_intervals() -> None:
    """Publish each group's card result only when its confidence interval clears zero."""
    index = _index()
    index["public_card_test"] = {
        "vct": {"cards": 12, "rounds": 31, "hit_rate": 0.6, "baseline_rate": 0.4,
                "difference": 0.2, "difference_interval": [0.05, 0.3]},
        "gc": {"cards": 4, "rounds": 10, "hit_rate": 0.4, "baseline_rate": 0.5,
               "difference": -0.1, "difference_interval": [-0.2, 0.02]},
    }
    rendered = render_numbers(index)
    assert "Public-card test" in rendered
    assert "12 cards" in rendered and "31 rounds" in rendered
    assert "60.0%" in rendered and "40.0%" in rendered
    assert "+20.0 pp" in rendered and "+5.0 pp to +30.0 pp" in rendered
    assert "4 cards" not in rendered
    index["public_card_test"]["vct"]["difference_interval"][0] = 0
    assert "Public-card test" not in render_numbers(index)


def test_public_card_groups_share_one_sentence() -> None:
    """Render both positive group results in one public-card test sentence."""
    index = _index()
    index["public_card_test"] = {
        "vct": {"cards": 12, "rounds": 31, "hit_rate": 0.6, "baseline_rate": 0.4,
                "difference": 0.2, "difference_interval": [0.05, 0.3]},
        "gc": {"cards": 4, "rounds": 10, "hit_rate": 0.7, "baseline_rate": 0.5,
               "difference": 0.2, "difference_interval": [0.1, 0.3]},
    }

    paragraphs = render_numbers(index).split("\n\n")
    card_sentences = [paragraph for paragraph in paragraphs if paragraph.startswith("Public-card test")]
    assert len(card_sentences) == 1
    assert "VCT: 12 cards, 31 rounds" in card_sentences[0]
    assert "Game Changers: 4 cards, 10 rounds" in card_sentences[0]
    assert card_sentences[0].endswith(").")


def test_first_screen_and_public_card_results_include_eligible_counts() -> None:
    """Publish fake selected-card denominators and first-screen results for each group."""
    index = _index()
    index["public_card_test"] = {
        "vct": {"cards": 12, "selected_cards": 15, "excluded_no_casts": 3,
                "rounds": 31, "hit_rate": 0.6, "baseline_rate": 0.4,
                "difference": 0.2, "difference_interval": [0.05, 0.3],
                "use_today": {"cards": 8, "selected_cards": 10, "excluded_no_casts": 2,
                              "rounds": 20, "hit_rate": 0.65, "baseline_rate": 0.35,
                              "difference": 0.3, "difference_interval": [0.1, 0.4]}},
        "gc": {"cards": 6, "selected_cards": 9, "excluded_no_casts": 3,
               "rounds": 18, "hit_rate": 0.7, "baseline_rate": 0.5,
               "difference": 0.2, "difference_interval": [0.1, 0.3],
               "use_today": {"cards": 4, "selected_cards": 7, "excluded_no_casts": 3,
                             "rounds": 12, "hit_rate": 0.75, "baseline_rate": 0.45,
                             "difference": 0.3, "difference_interval": [0.15, 0.45]}},
    }

    rendered = render_numbers(index)
    assert "12 of 15 selected cards had an eligible cast in the latest match" in rendered
    assert "6 of 9 selected cards had an eligible cast in the latest match" in rendered
    first_screen = next(line for line in rendered.split("\n\n") if line.startswith("First-screen test:"))
    assert "Use today utility cards picked from earlier matches" in first_screen
    assert "VCT: 65.0% versus 35.0% league baseline, +30.0 pp (95% CI +10.0 pp to +40.0 pp)" in first_screen
    assert "8 of 10 first-screen cards had an eligible cast in the latest match" in first_screen
    assert "Game Changers: 75.0% versus 45.0% league baseline, +30.0 pp (95% CI +15.0 pp to +45.0 pp)" in first_screen
    assert "4 of 7 first-screen cards had an eligible cast in the latest match" in first_screen
    index["public_card_test"]["gc"]["use_today"]["difference_interval"] = [-0.01, 0.45]
    first_screen = next(line for line in render_numbers(index).split("\n\n") if line.startswith("First-screen test:"))
    assert "VCT: 65.0%" in first_screen
    assert "Game Changers" not in first_screen


def test_first_screen_results_require_a_strictly_positive_interval() -> None:
    """Suppress each first-screen result whose interval touches or crosses zero."""
    index = _index()
    result = {"cards": 3, "selected_cards": 4, "excluded_no_casts": 1,
              "rounds": 8, "hit_rate": 0.6, "baseline_rate": 0.4,
              "difference": 0.2, "difference_interval": [-0.01, 0.3]}
    index["public_card_test"] = {"vct": {"use_today": result}}
    assert "First-screen test:" not in render_numbers(index)
    result["difference_interval"][0] = 0
    assert "First-screen test:" not in render_numbers(index)
    result["difference_interval"][0] = 0.01
    assert "VCT: 60.0%" in render_numbers(index)
    del result["selected_cards"]
    assert "3 of 4 first-screen cards had an eligible cast" in render_numbers(index)


def test_readme_rebuild_orders_validation_and_placebo_before_export() -> None:
    """List the jobs required to reconstruct validation and team-specific copy."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Rebuild the aggregates", 1)[1].split("## Tests", 1)[0]
    jobs = ["extract_job", "zones_job", "history_compare_job", "candidates_job",
            "metrics_job", "pipeline.jobs.other_team_history_job", "export_job", "readme_numbers.py"]
    assert [section.index(job) for job in jobs] == sorted(section.index(job) for job in jobs)