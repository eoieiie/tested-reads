# AI Showcase: how we built Tested Reads with Junie

Tested Reads was built by **Junie CLI**, JetBrains' AI coding agent, running headless from task files we wrote. Junie wrote the product code: the GRID data pipeline, the statistics, the export, the web app, the team brief and the tests. **87 of the 135 commits** in this repository are Junie's (`[junie]` prefix). The other 48 are ours: repository setup and Junie guideline edits, data, export and log regenerations, a text-only rewording of the card responses, an evaluation script with its tests, an update to the log tool, a styling pass on the web app, the live demo link in the README, fixes that let a fresh clone run from the README alone, a round of fixes from walking the app as a first-time visitor, and this write-up. Our job was to write precise tasks, hold a strict finish line and review every result on the real screen. In three days of Junie commits with a verify line, 13 to 15 December, the suite grew from **176 pytest, 37 Vitest and 17 Playwright tests** in the first Junie commit with a verify line to 279, 132 and 136, and today it holds **287 pytest, 138 Vitest and 173 Playwright tests**, all passing.

## The loop
1. **One task file per run.** Each run gets a short English task: what to change, what must not change, which tests to add, and the finish line. The repository rules in `.junie/AGENTS.md` apply to every run.
2. **Headless and repeatable.** `junie --trust-project --output-format=text --task "$(cat task.txt)"` runs in the terminal, signed in with a JetBrains account, under a time limit. We ran Junie 103 times on this repository; a typical run took 11 minutes (median), so runs could be queued back to back.
3. **A fixed finish line.** After a run a chain script builds the app and runs pytest, the test-diff guard (`tools/check_tests_diff.py`), Vitest, Playwright and the public-text check (`tools/check_public_text.py`). It commits only when Junie finished cleanly and every check passed, and it writes the results into the commit message as a verify line. The last 64 Junie commits, every one since the finish line was set up on 13 December, carry that verify line: 62 committed by the chain script, and 2 whose message notes a step done by hand (a finish line run after Junie's run reached its time limit, and a site-badge size fix). The latest Junie commit message records pytest 279 passed, Vitest 132 passed and Playwright 136 passed, each with return code 0.
4. **Review on the real thing.** We open the built app on real data, read the diff and look at screenshots of the coach's flow. What we find goes into the next task file with the evidence.

## Guardrails that made Junie fast and safe
- **Everything is on record in the repository.** `docs/JUNIE_LOG.md` lists every Junie commit with its date, title and the check results recorded in its commit message, and counts the verify lines (64) and the commits that note a step done by hand (2). It is generated from git history by `tools/junie_log.py`, and `.junie/AGENTS.md` holds the rules Junie follows.
- **Tests only move forward.** `.junie/AGENTS.md` tells Junie never to delete or weaken a test, and `tools/check_tests_diff.py` enforces it on every run by comparing test functions, assertions and skip markers with the last commit: 266 test functions and 1,418 assertions today, 0 deleted or skipped.
- **Licensed data stays private.** Junie analyses the official GRID data where it lives, outside the repository. Raw data, extracts and caches never enter git; tests run on a fake GRID-like generator (`tools/make_fake_series.py`), and only aggregated outputs under `web/public/data/` are committed.
- **Public output is checked automatically.** `tools/check_public_text.py` scans the exported JSON and the built bundle for raw ids or id-like numbers before anything ships: 784 files, 0 findings.

## What the loop keeps in place
Each guardrail below came out of the review loop, is written into the next task file with its evidence, and is held by a test:

| Reviewed by | Guardrail | Held by |
|---|---|---|
| Diff review | Crash messages carry only an approved error-line format | A strict error-line format and a test |
| Diff review | Log files are created private from the first byte | Atomic private file creation and a test |
| Pre-commit check | Test files contain no literal ids | Ids built at runtime, plus a test that the whole repo passes the check |
| Screenshot review | Every league comparison rests on a baseline of enough matches | A fixed baseline, a minimum baseline size and a regression test |
| Public-text check | Card text shows display names only | Display names everywhere; the check runs on every build |
| Screenshot review | Suggestions respect attack and defence | Side-aware sentence templates for every situation, each with a test |
| Methods review | Baselines use only matches before the test match | A test where file order and dates disagree |
| Methods review | The card test and the app choose cards through one path | One selection module, `pipeline/selection.py`, used by both, with tests |
| Data review | "Cast from" is the caster position | "Cast from" everywhere, from the caster position in the official ability supplement |
| Screenshot review | The map keeps its size on high-density (Retina) screens | A device-scale-2 stability test for every map view |
| Screenshot review | The brief prints as one light page while the screen stays dark | Print-media colour checks and one-page PDF tests for one-, two- and three-read briefs on A4 and Letter |
| Screenshot review | Numbered brief markers keep clear of map labels | A tested marker-placement function that keeps markers off callout names, site badges and spot labels |
| Screenshot review | Site lines read as wins after the plant, ranked by the lower end of the 95% interval | Fixed sentence templates and an e2e check on the real data |
| Screenshot review | Moving tests to the new page layout keeps every check | An expect() count compared before and after, which only grows (1,231 to 1,674) |
| Screenshot review | Map outlines are smooth with no stray islands, and site labels never overlap | Silhouette unit tests on the real map files and a label-box test |
| Screenshot review | The key number says what it measures, and every page names the matches behind its numbers | Scope keys in the export for each page, shown only when they match the counts they describe, and e2e checks on the real data for every page |
| Data review | Teams that share a display name keep their own numbers | Metrics and export join teams by GRID team id, with a test of two teams under one name and an export count of shared names |

## Making the numbers trustworthy
The utility cards on the first screen are chosen by the same code the app uses, from a team's earlier matches, and scored on that team's latest match on each map against a league baseline built from matches before it. Intervals use a series-level bootstrap so one long series cannot dominate. Use today utility reads held **43.0% vs 20.5%** league in VCT and **53.3% vs 23.0%** in Game Changers. A one-time test with the card rules locked first chose VCT cards once from the first two thirds of match dates and scored them on the last third: 25.1% vs 20.0% league, +5.0 pp (95% CI -3.3 to +13.9 pp), with 17 of the 42 selected cards scored and no Game Changers cards selected. Without the card thresholds, utility reads still beat the league baseline by **+5.2 pp in VCT** (95% CI +2.1 to +7.9 pp) and **+6.2 pp in Game Changers** (95% CI +2.8 to +9.5 pp). With another team's history swapped in, the hit rate falls below the league baseline, so these utility reads are specific to the team.

## JetBrains tools
- **Junie CLI:** 87 commits of product code: pipeline, statistics, export, web app, brief and their tests.

## Demo video
Narration is speech synthesis trained on the entrant's own voice.
