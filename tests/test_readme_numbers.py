"""Tests for data-driven README validation numbers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline.jobs.extract_job import EXPORT_EVENT_PREFIXES
from tools.readme_numbers import main, render_numbers


def _index() -> dict[str, object]:
    """Return a fake-only validation index."""
    metric = {
        "model_rate": 0.6,
        "baseline_rate": 0.4,
        "n": 4038,
        "team_specific": True,
        "team_specific_check": {
            "other_team_edge": -0.02,
            "difference": 0.22,
            "difference_interval": [0.1, 0.3],
        },
    }
    return {
        "validation": {
            group: {
                "passed": ["c"],
                "features": {
                    "a40": metric,
                    "c": metric,
                    "f": {**metric, "team_specific": False},
                },
            }
            for group in ("vct", "gc")
        }
    }


def test_render_numbers_uses_index_values_and_group_labels() -> None:
    result = render_numbers(_index())

    assert "| VCT | Utility | +20.0 pp (60.0% vs 40.0%, n=4,038; pass)" in result
    assert "| Game Changers | Weak spots |" in result
    assert "+22.0 pp [+10.0, +30.0 pp]" in result
    assert "Team-specific check passed: Attack plan (0:40) (VCT, Game Changers); Utility (VCT, Game Changers)." in result
    assert "Not passed: Weak spots (VCT, Game Changers)." in result


def test_main_prints_markdown_from_supplied_fake_index(tmp_path: Path, capsys) -> None:
    index_path = tmp_path / "index.json"
    index_path.write_text(json.dumps(_index()), encoding="utf-8")

    assert main(["--index", str(index_path)]) == 0
    output = capsys.readouterr().out
    assert (
        "| Group | Signal | Held-out model vs league | Other-team history edge | Real minus other-team (95% interval) | Team-specific check |"
        in output
    )


def test_readme_does_not_name_unused_jetbrains_tools() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")

    assert re.search(r"\b(?:PyCharm|WebStorm|Air)\b", readme, re.IGNORECASE) is None


def test_readme_event_prefixes_match_extract_export() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    event_argument = re.search(r'--events "([^"]*)"', readme)

    assert event_argument is not None
    assert tuple(event_argument.group(1).split(",")) == EXPORT_EVENT_PREFIXES