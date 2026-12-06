# Cloud9 scouting tool

## Development

- Run tests: `.venv/bin/python -m pytest -q`
- Check that test coverage has not regressed: `.venv/bin/python tools/check_tests_diff.py`
- Generate fake event data: `.venv/bin/python tools/make_fake_series.py /tmp/fake-series.zst --seed 7`
- Install the data-guard pre-commit hook: `.venv/bin/python tools/install_hooks.py`
- Run a pipeline job through the safe runner: `C9_LOG_DIR=/tmp/c9-logs .venv/bin/python tools/safe_run.py pipeline.some_job`