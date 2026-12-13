"""Tests for the other-team-history job entry point."""

from pipeline.jobs import other_team_history_job, placebo_job


def test_main_is_existing_job_main() -> None:
    """The public entry point delegates without changing job behavior."""
    assert other_team_history_job.main is placebo_job.main