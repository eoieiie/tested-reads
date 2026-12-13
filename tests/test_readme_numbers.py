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
    assert "They are specific to the team: with another team's history in place of theirs" in result
    assert _index()["method"] in result
    assert "placebo" not in result.casefold()
    assert "Descriptive" not in result
    assert "Also common" not in result
    assert "Not passed" not in result and "Not built" not in result
    without_team_specific = _index()
    without_team_specific["team_specific_headline"] = {"vct": True, "gc": False}
    assert "They are specific to the team" not in render_numbers(without_team_specific)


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


def test_readme_rebuild_orders_validation_and_placebo_before_export() -> None:
    """List the jobs required to reconstruct validation and team-specific copy."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Rebuild the aggregates", 1)[1].split("## Tests", 1)[0]
    jobs = ["extract_job", "zones_job", "history_compare_job", "candidates_job",
            "metrics_job", "pipeline.jobs.other_team_history_job", "export_job", "readme_numbers.py"]
    assert [section.index(job) for job in jobs] == sorted(section.index(job) for job in jobs)