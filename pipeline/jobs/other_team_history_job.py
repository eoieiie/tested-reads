"""Expose the other-team-history check as a pipeline job."""

from pipeline.jobs.placebo_job import main


if __name__ == "__main__":
    raise SystemExit(main())