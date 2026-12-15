# Junie log

This project was built with Junie CLI run headless from task files, following the rules in `.junie/AGENTS.md`.
Runs end on a finish line (build, pytest, test-diff guard, Vitest, Playwright and the public-text check);
a chain script commits only when every check passes and writes the results into the commit message as a verify line.

- Junie commits: 87 of 110 repository commits through the last Junie commit
- First and last Junie commit dates: 2026-12-06 / 2026-12-15
- Junie commits with a verify line: 64
- Junie commits whose message notes a step done by hand: 2
- pytest passed, first / latest: 176 / 279
- Vitest passed, first / latest: 37 / 132
- Playwright passed, first / latest: 17 / 136
- Latest tests diff: functions 259->259, asserts 1394->1394, deleted files 0
- Regenerate: `python tools/junie_log.py`

| Date | Hash | Title | pytest passed | tests diff | Vitest passed | Playwright passed | public text |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-06 | a9c4621 | T1+T2: data guards, safe runner, fake GRID-like data generator | - | - | - | - | - |
| 2026-12-06 | 2d23075 | T3 + A1 + T4: extraction (rounds, samples, kills, plants, winners, economy, casts) and zones named from public callouts | - | - | - | - | - |
| 2026-12-06 | 0448c52 | T5-T8: player x agent zone cards, Operator preset, latest-match holdout with baselines and bootstrap intervals, reliable habits, rounds to watch | - | - | - | - | - |
| 2026-12-06 | a61d9c9 | A3: held-out measurement of six recommendation candidates (thin site, first duel spot, utility spot, next buy, retake timing, weak situation) with unit bootstrap intervals | - | - | - | - | - |
| 2026-12-06 | bfcd175 | T10: recommendations (attack plan, utility to clear, weak spots) from held-out-validated candidates, aggregate-only export for the web app, data and Riot notices, MIT license | - | - | - | - | - |
| 2026-12-06 | 5012928 | T11 v0: static web app (Use today, map, Attack plan / Utility to clear / Weak spots / Opponent habits tabs, rounds to watch, About the numbers) + display names and sentence templates | - | - | - | - | - |
| 2026-12-06 | 282f4d1 | v0 fixes: inline rounds to watch with Playwright check, Use today shows only edges (use_today rules), habit cards match the ranked player x agent, default 0-20 s | - | - | - | - | - |
| 2026-12-06 | a6dd35f | v0 fixes 2: full-width rounds-to-watch under Use today, compact rows with dates, no placeholder cards | - | - | - | - | - |
| 2026-12-06 | d1a3090 | v1 pipeline: leakage-free league baselines (earlier matches only), series-level cluster bootstrap, 8 measured / 3 passed, team grouping by GRID id, Wilson + multi-match card gating, short card fields with rule-based plans, Operator view data, per-item map layers | - | - | - | - | - |
| 2026-12-06 | d6f59b1 | web v1: short cards with side tag and Plan for it, map layers per selected item with 5-step colour ramp and legend, Attack plan / Utility / Weak spots summaries without repeated lines, Operator view, validation table from cluster bootstrap | - | - | - | - | - |
| 2026-12-06 | 9136e0e | v1 fixes: league baseline for habits (regression test), baseline-size gates, Use today only from validated features, map layer selected on load with smooth heatmap and merged legend steps | - | - | - | - | - |
| 2026-12-06 | 836e256 | export prunes stale team/map files inside the output folder only (regression test) | - | - | - | - | - |
| 2026-12-06 | 19e3e3f | v1 fixes 3: team display names in all public text (id leak check), side-correct weak-spot headlines and plans for 12 situations, map layer fallback on load | - | - | - | - | - |
| 2026-12-06 | a10e7a4 | plain-English measurement labels, Operator positions counted once per round with shared denominators, default legend title | - | - | - | - | - |
| 2026-12-06 | 1cd0f32 | v2 pipeline: date-ordered cuts (chronology), placebo test (team histories swapped), Use today fill order (all maps, other maps, descriptive), Cloud9-opponent default team, Operator per-round fields, self-scout fields, public-text check | - | - | - | - | - |
| 2026-12-06 | cc35f2b | placebo for weak spots, team-specific gate (only Utility kept its edge vs another team's history), use_today_features, baseline sizes with scheduled_start cuts | - | - | - | - | - |
| 2026-12-06 | 7e398d9 | web v2: Cloud9-opponent default, never-empty Use today with scope tags, descriptive cards, self-scout view, Operator per-round view, printable one-page brief, team-specific check in About, README for judges with generated numbers | - | - | - | - | - |
| 2026-12-06 | d28f18c | v2 fixes: time inside summary sentences, Operator holder counts over Operator rounds, no negative zero in percentages | - | - | - | - | - |
| 2026-12-06 | 033612d | README for judges: Tested Reads, how each signal is tested (held-out, earlier-series baseline, cluster bootstrap, placebo), true JetBrains facts, rebuild events from one constant | - | - | - | - | - |
| 2026-12-06 | 59c582c | per team-map data period and group coverage, placed vs thrown utility plans, headline numbers as edge over the league | - | - | - | - | - |
| 2026-12-07 | 7b0e30c | four new candidate signals measured (pistol, attack site by buy, post-plant spots, execution timing); public output shows standout tendencies and measured headline results only; hidden empty tabs, other-map cards grouped, match period, stronger map layer | - | - | - | - | - |
| 2026-12-07 | b7e71d8 | layout: Use today heading and grids aligned, other-map cards in their own full-width section, thousands separators in coverage | - | - | - | - | - |
| 2026-12-13 | 56b510a | G1: add Game Changers 2025 and Championship data, measure gc history variants | - | - | - | - | - |
| 2026-12-13 | fc5f779 | G2: seen in N matches, at most one other-map card in Use today, dot rendering for small map layers | 176 | functions 174->176, asserts 871->881, deleted files 0 | 37 | 17 | rc 0 |
| 2026-12-13 | a8e0425 | T19 coach personalization: ratings, pins, notes, facet weights, reason line, export/import/reset, first question, example profiles | 177 | functions 176->177, asserts 881->889, deleted files 0 | 50 | 20 | rc 0 |
| 2026-12-13 | c1a268e | T20+T21 player prep cards: Cloud9 roster, attack lanes, habit timelines, Players tab with three measured lines and one-page print | 186 | functions 177->186, asserts 889->943, deleted files 0 | 56 | 22 | rc 0 |
| 2026-12-13 | 0ff13ac | T20+T21 finish: players export with roster, lanes and habit timelines, Players tab lines and one-page print | 186 | functions 186->186, asserts 943->949, deleted files 0 | 57 | 23 | rc 0 |
| 2026-12-13 | 055fd65 | T22 habit management: readability by event, date slider, change-this-habit goals in the coach profile | 186 | functions 186->186, asserts 949->949, deleted files 0 | 61 | 24 | rc 0 |
| 2026-12-13 | 3d2b81a | T19 follow-up: Use today pool of all validated reads once a coach profile exists, realistic example profiles, README and About for coach features | 186 | functions 186->186, asserts 949->949, deleted files 0 | 63 | 25 | rc 0 |
| 2026-12-13 | 5944c4c | T19 follow-up: demo default map with the most on-map Use today reads among the latest Cloud9 series maps | 192 | functions 186->187, asserts 949->950, deleted files 0 | 63 | 25 | rc 0 |
| 2026-12-13 | 3dbaca1 | T21 follow-up: labelled player card lines and plain-language habit lines in cards, habits and print | 192 | functions 187->187, asserts 950->950, deleted files 0 | 64 | 26 | rc 0 |
| 2026-12-13 | 2ae6069 | T19 follow-up: visible words on rating buttons, On map tag that follows the top card, demo case where a coach profile brings in a new card | 192 | functions 187->187, asserts 950->950, deleted files 0 | 65 | 27 | rc 0 |
| 2026-12-13 | 4c1277d | Judge round 1 fixes: denominators read as counted, unambiguous time wording, one cast time window for evaluation and public cards, passes guard, cast spot labels | 194 | functions 187->189, asserts 950->963, deleted files 0 | 65 | 27 | rc 0 |
| 2026-12-13 | ff9d49e | Judge round 1 fixes: watch rows with opponent, event, map and round, no repeated cards on the first screen, map contrast and legend, README opens with a real case | 196 | functions 189->191, asserts 963->972, deleted files 0 | 66 | 30 | rc 0 |
| 2026-12-13 | 8832fd0 | Judge round 1 follow-up: short action plans, default view with three on-map Use today cards, re-measured coach demo, README case from the default view | 198 | functions 191->193, asserts 972->980, deleted files 0 | 67 | 30 | rc 0 |
| 2026-12-13 | 669afa0 | Judge round 1 follow-up: watch rows show each round's real cast moment after barriers drop | 200 | functions 193->195, asserts 980->984, deleted files 0 | 67 | 31 | rc 0 |
| 2026-12-13 | 1c097bc | Judge round 1 follow-up: one tidy map legend block, README demo line without share counts | 200 | functions 195->195, asserts 984->984, deleted files 0 | 67 | 33 | rc 0 |
| 2026-12-13 | 1019070 | Judge round 2 fixes: plans per utility type written around the cast spot, early-window titles that match evidence, lighter cards, no pointer-only tab | 202 | functions 195->197, asserts 984->997, deleted files 0 | 67 | 34 | rc 0 |
| 2026-12-13 | 0ffa3f1 | Judge round 2 fixes: reason lines for coach ranking, moved-out note, shared Operator line, habits on the selected map, evidence rounds in the brief | 202 | functions 197->197, asserts 997->997, deleted files 0 | 68 | 37 | rc 0 |
| 2026-12-13 | a94f0f6 | Judge round 2 fixes: time-ordered public-card test with the public selection rules (VCT +22.3 pp, GC +28.9 pp), prediction test named as such, reproduction steps with validation and other-team history | 208 | functions 197->203, asserts 997->1024, deleted files 0 | 69 | 37 | rc 0 |
| 2026-12-13 | 56c64fe | Judge round 3 fixes: one source for player habit summary and detail, early-setup titles that cover the denominator, shared Operator line, lane share rule, watch rows grouped by match, first-screen subset in the public-card test | 208 | functions 203->203, asserts 1024->1047, deleted files 0 | 71 | 39 | rc 0 |
| 2026-12-13 | 3dba614 | Judge round 3 fixes: plans that name the approach callout, action-only weak-spot plans, first-screen variety rule in export and coach ranking | 212 | functions 203->207, asserts 1047->1064, deleted files 0 | 73 | 39 | rc 0 |
| 2026-12-13 | 468337b | Judge round 3 fixes: approach callout must be clearly on the attacker side, default view prefers Use today cards from several opponent players | 215 | functions 207->210, asserts 1064->1075, deleted files 0 | 73 | 39 | rc 0 |
| 2026-12-14 | 1602bcc | Judge round 3 fixes: approach into a cast spot measured from attacker movement, used only with enough rounds and a clear majority | 217 | functions 210->212, asserts 1075->1087, deleted files 0 | 73 | 39 | rc 0 |
| 2026-12-14 | af75bf5 | Judge round 3 fixes: first-screen test of the Use today cards (VCT +22.5 pp, GC +30.3 pp) in README and About, eligible-cast counts for both card tests | 219 | functions 212->214, asserts 1087->1100, deleted files 0 | 74 | 39 | rc 0 |
| 2026-12-14 | d0ac238 | Judge round 3 fixes: default view ranks by total evidence before player variety, verbs per utility family | 236 | functions 214->216, asserts 1100->1104, deleted files 0 | 74 | 39 | rc 0 |
| 2026-12-14 | 5192fc3 | Judge round 4 fixes: cast-from meaning on map and plans, approach from rounds against this opponent with league fallback, no site as approach, weak-spot plans backed by their numbers | 240 | functions 216->220, asserts 1104->1118, deleted files 0 | 74 | 40 | rc 0 |
| 2026-12-14 | 5489a83 | Judge round 4 fixes: complete player cards (lane, their risk, today, rounds) with status lines, dedup habits, habit agent and goal date from data, three numbered markers in the brief | 242 | functions 220->222, asserts 1118->1124, deleted files 0 | 76 | 42 | rc 0 |
| 2026-12-14 | 252ecf8 | Judge round 4 fixes: plan-first Use today cards with one evidence round inline, rating buttons behind one Rate toggle | 242 | functions 222->222, asserts 1124->1124, deleted files 0 | 78 | 43 | rc 0 |
| 2026-12-14 | 3f91bc4 | Judge round 4 fixes: nested time-split card check (build, select, final) and sampling-gap flag in metrics | 244 | functions 222->224, asserts 1124->1152, deleted files 0 | 78 | 43 | rc 0 |
| 2026-12-14 | a78b132 | Judge round 4 fixes: plans lead with the approach and end with one action per ability, no identical plans on a team-map | 247 | functions 224->227, asserts 1152->1166, deleted files 0 | 78 | 43 | rc 0 |
| 2026-12-14 | f1b015c | Own screen review fixes: one Use today card per player and cast spot, plans without approach counts, Players tab Operator side line, status lines and order, evidence rounds grouped by match | 247 | functions 227->227, asserts 1166->1169, deleted files 0 | 81 | 43 | rc 0 |
| 2026-12-14 | e5611d7 | Own screen review follow-up: two evidence rounds grouped by match, action-only Today line, brief order and marker range, Use today row fill, Operator spots by count, one button row | 247 | functions 227->227, asserts 1169->1169, deleted files 0 | 83 | 46 | rc 0 |
| 2026-12-14 | a7e0598 | Judge round 5 fixes 1-2: cast-from wording without placement claims, conditional one-sentence plans, rate-vs-league chips, route-in line with attacker-move counts, map route arrow | 247 | functions 227->227, asserts 1169->1186, deleted files 0 | 84 | 47 | rc 0 |
| 2026-12-14 | 67959d2 | Judge round 5 fix 3: card test selects through the export's Use today path (pipeline/selection.py), denominators in public_card_test | 251 | functions 227->231, asserts 1186->1216, deleted files 0 | 85 | 47 | rc 0 |
| 2026-12-14 | c741f8b | Card test scope line without team-map count, singular counts, README selection path and card summary | 252 | functions 231->232, asserts 1216->1222, deleted files 0 | 86 | 47 | rc 0 |
| 2026-12-14 | c243119 | Screen polish: moved-out line in card headline format, brief map markers clear of callout names, Rate · Pin toggle label | 252 | functions 232->232, asserts 1222->1222, deleted files 0 | 87 | 47 | rc 0 |
| 2026-12-14 | 82427fc | Brief map markers also clear of site badges and spot labels | 252 | functions 232->232, asserts 1222->1222, deleted files 0 | 88 | 47 | rc 0 |
| 2026-12-14 | cf859f0 | Header without brand mark, scope and data notices stated as what the app covers | 252 | functions 232->232, asserts 1222->1226, deleted files 0 | 88 | 48 | rc 0 |
| 2026-12-14 | caef117 | Junie log generated from git history (tools/junie_log.py, docs/JUNIE_LOG.md) and README pointer | 256 | functions 232->236, asserts 1226->1276, deleted files 0 | 88 | 48 | rc 0 |
| 2026-12-14 | 77be343 | Dark matchday design: self-hosted Barlow fonts, Tested Reads logo and favicon, ability icons and agent badges, first screen with big rates and comparison bars | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 91 | 49 | rc 0 |
| 2026-12-14 | ad99a57 | Dark matchday design for tabs, players, Rounds to watch, rating, Coach, About the numbers, empty and error states | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 92 | 51 | rc 0 |
| 2026-12-14 | e7058b2 | Dark matchday design for the brief and print views, final layout pass | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 92 | 56 | rc 0 |
| 2026-12-14 | 790c8dc | Design polish: sticky tab rail, picker chevrons, narrow-card subject row, map route arrow and marker icon, icons for weak spots, routes and Operator, player badges | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 93 | 58 | rc 0 |
| 2026-12-14 | 2636f73 | Player header groups agent badges with the name; map marker icon, route arrow and labels no longer overlap | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 94 | 58 | rc 0 |
| 2026-12-14 | 95b6cf5 | Map labels pick a free spot around the cast-from ring, clear of site labels and brief markers | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 97 | 58 | rc 0 |
| 2026-12-14 | 37447bd | Map canvas keeps a fixed size on high-density screens (no resize feedback loop) | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 98 | 70 | rc 0 |
| 2026-12-14 | 3bb48fe | About the numbers keeps punctuation with the headline result lines | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 98 | 71 | rc 0 |
| 2026-12-14 | 09d6dcc | Player cards with big lane and risk numbers, equal player buttons, larger agent badges and a single-line first-screen header | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 99 | 75 | rc 0 |
| 2026-12-14 | d1da097 | Light print and PDF palette for the brief and player print, light print map; screen stays dark | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 99 | 76 | rc 0 |
| 2026-12-14 | a2496f5 | Player tab for every screen size: one row of equal player buttons, condition and action lines, Operator and habit headlines as big numbers, one-page print brief | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 100 | 78 | rc 0 |
| 2026-12-14 | 92be3b9 | Use today cards with evidence under the action and aligned buttons, brief meta line under the big number, square full-width brief map, every brief on one printed page | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 101 | 98 | rc 0 |
| 2026-12-14 | 5267380 | Brief map markers, ability icons and labels drawn fully inside the square map | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 110 | 102 | rc 0 |
| 2026-12-14 | 5526156 | Brief map ability disc drawn above the cast-from leader | 256 | functions 236->236, asserts 1276->1276, deleted files 0 | 113 | 106 | rc 0 |
| 2026-12-15 | 0e7afbc | Round context extraction, ultimate slots and situation round cells with an additive export check | 262 | functions 236->242, asserts 1276->1305, deleted files 0 | 113 | 106 | rc 0 |
| 2026-12-15 | 876fb0a | Left page menu with live counts, big key numbers on the first page and an Attack plan page | 262 | functions 242->242, asserts 1305->1305, deleted files 0 | 115 | 113 | rc 0 |
| 2026-12-15 | 1cd1ed6 | Context job and situation, map pool, veto and composition aggregates exported as new keys | 270 | functions 242->250, asserts 1305->1341, deleted files 0 | 115 | 113 | rc 0 |
| 2026-12-15 | 2e756db | Situations page with live counts by side, round, buy, score and ultimates, saved situations, map pool and compositions | 271 | functions 250->251, asserts 1341->1342, deleted files 0 | 120 | 116 | rc 0 |
| 2026-12-15 | c0b8c5b | Map drawn as a smooth walkable shape with site zones instead of grid dots | 271 | functions 251->251, asserts 1342->1342, deleted files 0 | 124 | 118 | rc 0 |
| 2026-12-15 | 3c42508 | Smooth site zones, clear site labels, fewer map islands and a compact map pool | 271 | functions 251->251, asserts 1342->1342, deleted files 0 | 126 | 120 | rc 0 |
| 2026-12-15 | bdd3963 | Use today keeps titles, rates and buttons on one line at 1440 and 1280 with the map under the cards | 271 | functions 251->251, asserts 1342->1342, deleted files 0 | 126 | 123 | rc 0 |
| 2026-12-15 | ffb4ef3 | Key number and round counts name what they measure and over which matches | 272 | functions 251->252, asserts 1342->1351, deleted files 0 | 127 | 125 | rc 0 |
| 2026-12-15 | fcc7e43 | Team numbers join by GRID team id, with match scopes for Operator on all maps, map pool and players | 274 | functions 252->254, asserts 1351->1373, deleted files 0 | 128 | 125 | rc 0 |
| 2026-12-15 | 93920b0 | Each page names the matches behind its numbers and the Operator menu number is labelled main holder | 274 | functions 254->254, asserts 1373->1373, deleted files 0 | 129 | 132 | rc 0 |
| 2026-12-15 | 3a81fc5 | Read cards show their matches out of the page's matches | 274 | functions 254->254, asserts 1373->1373, deleted files 0 | 130 | 132 | rc 0 |
| 2026-12-15 | d9986f3 | Reads name the area around the cast spot, habit rate and match test are named apart, and other-map counts name their map | 274 | functions 254->254, asserts 1373->1373, deleted files 0 | 130 | 133 | rc 0 |
| 2026-12-15 | 48cc706 | Read counts name their rounds, the first page ties its match test to today's cards, and Rounds to watch opens the read in the player brief | 279 | functions 259->259, asserts 1394->1394, deleted files 0 | 132 | 136 | rc 0 |
