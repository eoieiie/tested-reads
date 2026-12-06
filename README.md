# Cloud9 scouting tool

## Development

- Run tests: `.venv/bin/python -m pytest -q`
- Check that test coverage has not regressed: `.venv/bin/python tools/check_tests_diff.py`
- Generate fake event data: `.venv/bin/python tools/make_fake_series.py /tmp/fake-series.zst --seed 7`
- Install the data-guard pre-commit hook: `.venv/bin/python tools/install_hooks.py`
- Run a pipeline job through the safe runner: `C9_LOG_DIR=/tmp/c9-logs .venv/bin/python tools/safe_run.py pipeline.some_job`

## Data and notices

Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. Raw data is not included in this repository or the app; it can be loaded from the GRID starter repository through `STL_DATA_DIR`.

Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games.

The MIT License in `LICENSE` covers this code only, not GRID data.

This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.