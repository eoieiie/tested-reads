# Cloud9 opponent scouting

This VALORANT scouting tool turns official GRID match data into coach-friendly opponent tendencies: where players hold on defense, how teams use utility, and where Operator holders set up. A static web app presents aggregated, validated signals with map layers, round references, and a printable scouting brief.

## Limitations

### Held-out signal numbers

The table below is generated from `web/public/data/index.json` with `.venv/bin/python tools/readme_numbers.py`; held-out figures are not typed into the README by hand.

| Group | Signal | Held-out model vs league | Other-team history edge | Real minus other-team (95% interval) | Team-specific check |
| --- | --- | --- | --- | --- | --- |
| VCT | Attack plan (0:40) | +8.8 pp (42.0% vs 33.3%, n=1,413; pass) | +9.2 pp | -0.5 pp [-5.4, +3.7 pp] | not passed |
| VCT | Utility | +5.2 pp (39.6% vs 34.4%, n=3,201; pass) | -3.2 pp | +8.4 pp [+5.8, +10.6 pp] | passed |
| VCT | Weak spots | -6.9 pp (44.6% vs 51.4%, n=588; pass) | -4.4 pp | -2.5 pp [-7.3, +2.0 pp] | not passed |
| Game Changers | Attack plan (0:40) | +0.6 pp (47.9% vs 47.3%, n=1,023; not passed) | -1.1 pp | +1.6 pp [-3.3, +6.7 pp] | not passed |
| Game Changers | Utility | +6.4 pp (40.8% vs 34.3%, n=2,175; pass) | -2.9 pp | +9.3 pp [+6.1, +12.7 pp] | passed |
| Game Changers | Weak spots | -6.3 pp (45.7% vs 52.0%, n=315; pass) | -3.7 pp | -2.6 pp [-8.0, +3.7 pp] | not passed |

Team-specific check passed: Utility (VCT, Game Changers). Not passed: Attack plan (0:40) (VCT, Game Changers); Weak spots (VCT, Game Changers).

### Interpretation

The placebo comparison checks whether signals retain an edge when another team's history is substituted: Utility passed in both groups, while Attack plan (0:40) and Weak spots did not in either group. Holder positions represent where a player is at the end of the buy phase. Utility cast positions are cast locations, not landing locations. These are observed tendencies and associations, not causes or predictions.

## Open the demo

From the `web` directory, build and preview on the dedicated local preview port:

```sh
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 5611
```

Open the displayed local address; add `?data=fake` to browse the synthetic demo data. Stop the preview with Ctrl+C.

## Rebuild the aggregates

Use the read-only GRID starter repository as `STL_DATA_DIR` and keep extracted rounds, work files, and logs outside this repository in a private `C9_WORK_DIR`. Run these commands from the project root; the export job writes only approved aggregates to `web/public/data/`.

```sh
export STL_DATA_DIR=/path/to/grid-starter
export C9_WORK_DIR=/path/to/private-work
export C9_LOG_DIR="$C9_WORK_DIR/logs"

.venv/bin/python tools/safe_run.py pipeline.jobs.extract_job --events "VCT,VALORANT,Game Changers" --workers 4
.venv/bin/python tools/safe_run.py pipeline.jobs.zones_job
.venv/bin/python tools/safe_run.py pipeline.jobs.metrics_job
.venv/bin/python tools/safe_run.py pipeline.jobs.candidates_job
.venv/bin/python tools/safe_run.py pipeline.jobs.placebo_job
.venv/bin/python tools/safe_run.py pipeline.jobs.export_job
```

The safe runner stores private logs under `C9_LOG_DIR` and prints only approved aggregate summaries. Regenerate the README's numbers after exporting with `.venv/bin/python tools/readme_numbers.py`.

## Tests and checks

```sh
.venv/bin/python -m pytest -q
.venv/bin/python tools/check_tests_diff.py
cd web
npm run build
npm test -- --run
npm run test:e2e
cd ..
.venv/bin/python tools/check_public_text.py
```

## JetBrains tools

Junie CLI is used for agent-assisted product development; PyCharm and WebStorm support the Python pipeline and web app, respectively.

## Data and notices

Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. Raw data is not included in this repository or the app. Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games. The MIT License in `LICENSE` covers this code only, not GRID data.

This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.