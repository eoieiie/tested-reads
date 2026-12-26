# Tested Reads

VALORANT opponent scouting for Cloud9 and Game Changers coaches

Live demo, no sign-in: https://tested-reads.vercel.app

## A preparation case

On Haven, FlyQuest Red's Jazzyk1ns (Killjoy) cast Turret from C Garage in 48 of 76 defence rounds with an early Turret (used before or within 20 s after barriers drop): 63% vs league 20%. Evidence includes Map 5 Rounds 11 and 10 against Shopify Rebellion Gold at Game Changers NA - Split 1 2026. Plan: If Killjoy casts Turret from C Garage early, check the area around C Garage with a drone or utility before you push through Mid Doors.

Route in: Mid Doors · 6 of 11 attacker moves into C Garage in FlyQuest Red's defence rounds

## What it does

- Use today cards lead with a conditional response, then the rate against the league (for example 63% vs league 20%), k of n rounds, the number of matches and, where movement data shows one, the route in with its attacker-move count.
- Each card has a map layer so coaches can see where a tendency appears.
- Rounds to watch link signals to specific rounds for review.
- The Operator view summarizes where opposing Operator players hold.
- Cloud9 teams can use self-scout to review their own tendencies.
- A one-page brief brings the scouting notes together for sharing.

## For coaches

- Ratings and pins reorder reads to your style; your profile stays in your browser and can be exported or imported.
- The Players tab offers a one-page card per Cloud9 player: their utility at your lane, their Operator angle on your lane, and your own readable habit.
- Track habits by event, set a change-this-habit goal, and explore progress with the date slider.
- In the demo, select FlyQuest Red on Pearl, open Coach, and apply Trap-first: B Hall · Turret replaces A Main · Haunt in Use today.

## How the reads are checked

Each public card needs at least eight rounds, with the league rate outside the team's Wilson 95% interval; the method and results below are generated from `web/public/data/index.json` by `.venv/bin/python tools/readme_numbers.py`, except the one-time test, which `pipeline/jobs/frozen_final_job.py` scored.

Each utility read is built from earlier matches and tested on the team's latest match against a league baseline from matches before it.

Utility cast-from positions show where the player stood when casting. Approaches use attacker movement into that callout between the 20-, 30-, and 40-second samples, preferring rounds against the opponent and falling back to league-wide movement. An approach requires at least 10 eligible transitions and a 40% share; spawn, site, parent-area and unchanged origins, and transitions at or after a recorded plant are excluded.

The public-card and first-screen tests choose cards with the same selection code as the app's Use today (pipeline/selection.py), using only matches before each held-out match.

Prediction test without public-card selection thresholds: utility reads from earlier matches held in each team's latest match more often than a league baseline: +5.2 pp in VCT (95% CI +2.1 pp to +7.9 pp), +6.2 pp in Game Changers (95% CI +2.8 pp to +9.5 pp).

Public-card test of selected utility cards on eligible casts in the latest match (series-cluster bootstrap intervals): VCT: 79 cards, 615 rounds (card-rounds), 43.6% hit rate versus 21.3% league baseline, +22.3 pp (95% CI +16.1 pp to +27.9 pp); 79 of 109 selected cards had an eligible cast in the latest match; Game Changers: 56 cards, 455 rounds (card-rounds), 51.0% hit rate versus 22.1% league baseline, +28.9 pp (95% CI +20.6 pp to +35.7 pp); 56 of 74 selected cards had an eligible cast in the latest match.

First-screen test: Use today utility cards picked from earlier matches held in the team's latest match: VCT: 43.0% versus 20.5% league baseline, +22.5 pp (95% CI +15.8 pp to +28.7 pp); 73 of 100 first-screen cards had an eligible cast in the latest match; Game Changers: 53.3% versus 23.0% league baseline, +30.3 pp (95% CI +20.7 pp to +38.5 pp); 52 of 70 first-screen cards had an eligible cast in the latest match.

One-time test on later dates: with the card rules locked first, VCT cards chosen once from the first two thirds of match dates (88 matches) were scored on the last third (42 matches): 25.1% versus 20.0% league, +5.0 pp (95% CI -3.3 pp to +13.9 pp); 17 of the 42 selected cards had an eligible cast on those dates, and no Game Changers cards were selected.

Public-card test scope: The card test scores Use today reads on the selected map. VCT: 73 of 100 Use today utility reads on the map had a cast in the held-out match; 567 card-rounds over 349 distinct rounds in 40 matches; Game Changers: 52 of 70 Use today utility reads on the map had a cast in the held-out match; 424 card-rounds over 251 distinct rounds in 25 matches.

Other-team check: Utility reads are specific to the team: with another team's history in place of theirs, the hit rate falls below the league baseline.

## Open the demo

From the `web` directory, build and preview on the dedicated local preview port:

```sh
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 5611
```

Open the displayed local address (http://127.0.0.1:5611); add `?data=fake` to browse the synthetic demo data. Stop the preview with Ctrl+C.

## Rebuild the aggregates

Use the read-only GRID starter repository as `STL_DATA_DIR` and keep extracted rounds, work files, and logs outside this repository in a private `C9_WORK_DIR`. Run these commands from the project root; the export job writes only approved aggregates to `web/public/data/`.

```sh
export STL_DATA_DIR=/path/to/grid-starter
export C9_WORK_DIR=/path/to/private-work
export C9_LOG_DIR="$C9_WORK_DIR/logs"

.venv/bin/python tools/safe_run.py pipeline.jobs.extract_job --events "VCT Americas,VALORANT Masters,Game Changers NA - ,Game Changers Championship" --workers 4
.venv/bin/python tools/safe_run.py pipeline.jobs.zones_job
.venv/bin/python tools/safe_run.py pipeline.jobs.history_compare_job
.venv/bin/python tools/safe_run.py pipeline.jobs.candidates_job
.venv/bin/python tools/safe_run.py pipeline.jobs.metrics_job
.venv/bin/python tools/safe_run.py pipeline.jobs.other_team_history_job
.venv/bin/python tools/safe_run.py pipeline.jobs.export_job
.venv/bin/python tools/readme_numbers.py
.venv/bin/python tools/make_fake_export.py
npm --prefix web run build
.venv/bin/python tools/check_public_text.py web/public/data web/dist
```

The zones job downloads the public map callout file from valorant-api.com into `C9_WORK_DIR/callouts.json` if it is missing. The safe runner stores private logs under `C9_LOG_DIR` and prints only approved aggregate summaries. Refresh the headline text in this section from the generated output after exporting.

## Tests and checks

The Python tools use only the standard library of Python 3.14 (`compression.zstd` is new in that version); pytest is the only package. Create the environment once, with this name, because the tests start tools through it:

```sh
python3.14 -m venv .venv
.venv/bin/pip install pytest
```

Install the browser for the end-to-end run once: `cd web && npm ci && npx playwright install chromium`.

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

## How it was built

Built for the Cloud9 x JetBrains "Sky's The Limit" hackathon, the app was built with Junie CLI in headless runs from written task files, with rules in `.junie/AGENTS.md`; `tools/check_tests_diff.py` checks that tests only move forward, and every Junie commit with its date, title and check results is listed in `docs/JUNIE_LOG.md`, generated by `tools/junie_log.py`.

## Data and notices

Match data is the official GRID esports data provided for this hackathon and is shown only as aggregates. The repository and the app contain aggregates of this data only. Callout names and the minimap coordinate transform come from the community API valorant-api.com, which is not affiliated with Riot Games. The MIT License in `LICENSE` covers this code only, not GRID data.

This project isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.