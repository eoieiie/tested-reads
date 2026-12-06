# Tested Reads

VALORANT opponent scouting for Cloud9 and Game Changers coaches

## What it does

- Use today cards show the signal, its k/n sample count, and the league rate.
- Each card has a map layer so coaches can see where a tendency appears.
- Rounds to watch link signals to specific rounds for review.
- The Operator view summarizes where opposing Operator players set up.
- Cloud9 teams can use self-scout to review their own tendencies.
- A one-page brief brings the scouting notes together for sharing.

## How we test each signal

For each team and map, we hold out its latest match when testing a signal. The league baseline uses only earlier series, ordered by scheduled start time. We use a series-level cluster bootstrap to estimate uncertainty while keeping rounds from the same series together. For the placebo check, we substitute another team's history for the team's own history.

Only Utility passed the team-specific check, so only Utility drives Use today. Attack plan and Weak spots are labelled Descriptive.

The held-out edge over the league is the headline; placebo is shown as a pass/fail check. The generated numbers below come from `web/public/data/index.json` via `.venv/bin/python tools/readme_numbers.py`.

VCT: VCT Americas - Kickoff 2025, VCT Americas - Stage 1 2025, VALORANT Masters - Masters Toronto and VCT Americas - Stage 2 2025 (2025-01-16 to 2025-08-31)
Game Changers: Game Changers NA - Kickoff 2026, Game Changers NA - Split 1 2026 and Game Changers NA - Split 2 2026 (2026-02-20 to 2026-09-02)

| Group | Signal | Held-out edge vs league (95% interval) | Placebo check |
| --- | --- | --- | --- |
| VCT | Attack plan (0:40) | +8.8 pp [+3.5, +14.0 pp] (42.0% vs 33.3%, n=1,413) | Not passed |
| VCT | Utility | +5.2 pp [+2.1, +7.9 pp] (39.6% vs 34.4%, n=3,201) | Passed |
| VCT | Weak spots | -6.9 pp [-12.4, -2.0 pp] (44.6% vs 51.4%, n=588) | Not passed |
| Game Changers | Attack plan (0:40) | +0.6 pp [-6.2, +7.1 pp] (47.9% vs 47.3%, n=1,023) | Not passed |
| Game Changers | Utility | +6.4 pp [+3.1, +9.8 pp] (40.8% vs 34.3%, n=2,175) | Passed |
| Game Changers | Weak spots | -6.3 pp [-12.0, -0.9 pp] (45.7% vs 52.0%, n=315) | Not passed |

VCT: With another team's history, utility predictions do worse than the league average (31.2% vs 34.4%), so the gap to the placebo is larger than the edge over the league; we report the edge over the league.
Game Changers: With another team's history, utility predictions do worse than the league average (31.5% vs 34.3%), so the gap to the placebo is larger than the edge over the league; we report the edge over the league.

Team-specific check passed: Utility (VCT, Game Changers). Not passed: Attack plan (0:40) (VCT, Game Changers); Weak spots (VCT, Game Changers).

## Limitations

These are observed tendencies and associations, not causes or predictions. A holder's position is where they are at the end of the buy phase. Utility markers show cast locations, not where the ability landed.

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

.venv/bin/python tools/safe_run.py pipeline.jobs.extract_job --events "VCT Americas,VALORANT Masters,Game Changers NA - " --workers 4
.venv/bin/python tools/safe_run.py pipeline.jobs.zones_job
.venv/bin/python tools/safe_run.py pipeline.jobs.metrics_job
.venv/bin/python tools/safe_run.py pipeline.jobs.candidates_job
.venv/bin/python tools/safe_run.py pipeline.jobs.placebo_job
.venv/bin/python tools/safe_run.py pipeline.jobs.export_job
```

The zones job downloads the public map callout file from valorant-api.com into `C9_WORK_DIR/callouts.json` if it is missing. The safe runner stores private logs under `C9_LOG_DIR` and prints only approved aggregate summaries. Regenerate the README's numbers after exporting with `.venv/bin/python tools/readme_numbers.py`.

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

Junie CLI, running headless and signed in with a JetBrains account, wrote every product commit; those commit messages start with `[junie]`. Repository guidelines for Junie are in `.junie/AGENTS.md`. `tools/check_tests_diff.py` blocks deleted or weakened tests on every run.

## Data and notices

Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. Raw data is not included in this repository or the app. Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games. The MIT License in `LICENSE` covers this code only, not GRID data.

This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.