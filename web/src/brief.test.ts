import { describe, expect, it } from "vitest";
import type { EventCoverage, RecommendationItem, TeamMapData } from "./data";
import { cardKey, type CoachProfile } from "./coach";
import {
  formatGroupCoverage,
  formatHeadlineResult,
  formatFirstScreenTest,
  formatTodayTestLink,
  formatPublicCardTest,
  formatPublicCardScope,
  formatMatchPeriod,
  formatScopePeriod,
  formatScope,
  formatTeamSpecificHeadline,
  groupTodayItems,
  formatAlsoItem,
  displayPlan,
  splitPlan,
  formatBriefEvidence,
  formatBriefMarkerRange,
  sortOperatorSpots,
  selectBriefItems,
} from "./brief";

const recommendation = (
  title: string,
  score: number,
  options: Partial<RecommendationItem> = {},
): RecommendationItem => ({
  feature: "a40",
  title,
  line: title,
  headline: title,
  use_today: true,
  passes: true,
  validated: true,
  k: 3,
  n: 5,
  rate: 0.6,
  league_k: 2,
  league_n: 5,
  league_rate: 0.4,
  score,
  watch: [],
  ...options,
});

const teamData = (today: RecommendationItem[], attackPlan: RecommendationItem[] = []): TeamMapData => ({
  team: "Fake Team",
  map: "fakemapa",
  group: "vct",
  def_rounds: 20,
  today,
  attack_plan: attackPlan,
  utility: [],
  weak_spots: [],
  habits: [],
  players: [],
});

describe("brief helpers", () => {
  it("formats page scopes and preserves the legacy period when scope is missing", () => {
    const period = { start: "2025-01-01", end: "2025-08-31" };
    expect(formatScopePeriod({ matches: 7, start: "2025-02-01", end: "2025-06-30" }, period)).toBe("7 matches · Feb 2025 – Jun 2025");
    expect(formatScopePeriod({ matches: 1, start: "2025-02-01", end: "2025-02-28" }, period)).toBe("1 match · Feb 2025");
    expect(formatScopePeriod({ matches: 0, start: null, end: null }, period)).toBe("0 matches");
    expect(formatScopePeriod(undefined, period)).toBe("Matches Jan 2025 – Aug 2025");
    expect(formatScopePeriod(null, null)).toBe("");
  });
  it("splits conditional plans without changing their words", () => {
    expect(splitPlan("If a fake setup appears, clear it.")?.slice(1)).toEqual(["If a fake setup appears, ", "clear it."]);
    expect(splitPlan("Clear the fake setup.")).toBeNull();
    expect(splitPlan("If nothing happens,")).toBeNull();
  });
  it("limits evidence before grouping and labels the actual marker numbers", () => {
    const rounds = [4, 8, 6].map((round_number) => ({ opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 2, round_number }));
    expect(formatBriefEvidence(rounds)).toEqual(["vs Fake Rival · Fake Event · Map 2 · Rounds 4 and 8"]);
    expect(formatBriefEvidence([rounds[0], { ...rounds[1], opponent: "Other" }, rounds[2]])).toEqual([
      "vs Fake Rival · Fake Event · Map 2 · Round 4", "vs Other · Fake Event · Map 2 · Round 8",
    ]);
    expect(formatBriefEvidence([])).toEqual([]);
    expect([[], [1], [1, 2], [1, 2, 3], [1, 3]].map(formatBriefMarkerRange)).toEqual(["", "1", "1-2", "1-3", "1, 3"]);
  });
  it("sorts operator spots by descending count with alphabetical ties", () => {
    expect(sortOperatorSpots({ "C Main": 2, "B Site": 5, "A Site": 5, "A Main": 1 }))
      .toEqual([["A Site", 5], ["B Site", 5], ["C Main", 2], ["A Main", 1]]);
    expect(sortOperatorSpots({})).toEqual([]);
  });
  it("groups only matching player, cast spot and map after ranking", () => {
    const first = recommendation("Alarmbot", 10, { feature: "c", player: "Fake", spot: "B Site", ability: "alarmbot", map: "haven" });
    const second = recommendation("Nanoswarm", 9, { feature: "c", player: "Fake", spot: "B Site", ability: "nanoswarm", k: 39, n: 69, map: "haven", plan: "Across the league, attackers reach B Site through Mid (8 of 10): expect Killjoy. Keep moving on entry and clear the area around B Site with utility before you plant." });
    const others = [recommendation("Other player", 8, { player: "Other", spot: "B Site" }), recommendation("Other spot", 7, { player: "Fake", spot: "C Site" }), recommendation("Other map", 6, { player: "Fake", spot: "B Site", scope: "other_map", map: "lotus" }), recommendation("Unknown", 5)];
    const groups = groupTodayItems([first, ...others, second]);
    expect(groups.map((group) => group.item)).toEqual([first, ...others]);
    expect(groups[0].also).toEqual([second]);
    expect(formatAlsoItem(second)).toBe("Also from B Site: Nanoswarm · 60% vs league 40% (39 of 69 rounds). Keep moving on entry and clear the area around B Site with utility before you plant.");
    expect(formatAlsoItem({ ...second, self_plan: "Vary the cast." }, true)).toBe("Also from B Site: Nanoswarm · 60% vs league 40% (39 of 69 rounds). Vary the cast.");
    expect(formatAlsoItem({ ...second, plan: "Across the league, attackers reach B Site through Mid: expect Killjoy." })).toBe("Also from B Site: Nanoswarm · 60% vs league 40% (39 of 69 rounds).");
    expect(formatAlsoItem({ ...second, rate: 0.57, league_rate: 0.26, plan: "If Killjoy casts Nanoswarm from B Site early, keep moving.", action: "Keep moving on entry and clear the area around B Site with utility before you plant." })).toBe("Also from B Site: Nanoswarm · 57% vs league 26% (39 of 69 rounds). Keep moving on entry and clear the area around B Site with utility before you plant.");
    expect(displayPlan(second.plan)).toBe("Across the league, attackers reach B Site through Mid: expect Killjoy. Keep moving on entry and clear the area around B Site with utility before you plant.");
    expect(displayPlan("A count (8 of 10): unrelated.")).toBe("A count (8 of 10): unrelated.");
  });
  it("uses exported Use today cards in their existing priority order", () => {
    const layer = { grid: 10, cells: [], spot: null, site: null };
    const best = recommendation("On-map utility", 4, { layer, scope: "on_map" });
    const otherMap = recommendation("Other-map utility", 2, { map: "Sunset", scope: "other_map" });
    const fallback = recommendation("Attack observation", 1, { kind: "attack_plan", layer: null });
    const duplicate = recommendation("On-map utility", 0, { layer, scope: "on_map" });
    const excluded = recommendation("Not in today", 20, { layer, scope: "on_map" });
    const team = teamData([best, otherMap, fallback, duplicate], [excluded]);

    expect(selectBriefItems(team, "fake-team").map((item) => item.title)).toEqual([
      "On-map utility",
      "Other-map utility",
      "Attack observation",
    ]);
    expect(selectBriefItems(team, "fake-team")[1].scope).toBe("other_map");
  });

  it("keeps coach selections separate for equal display names", () => {
    const item = recommendation("Signal", 4);
    const team = teamData([item]);
    const profile: CoachProfile = {
      version: 1, prep_first: null, events: [], pins: [], notes: {}, goals: [],
      hidden: [cardKey("first-slug", team.map, item)],
    };
    expect(selectBriefItems(team, "first-slug", profile)).toEqual([]);
    expect(selectBriefItems(team, "second-slug", profile)).toEqual([item]);
  });

  it("keeps concise opponent and self-scout utility actions in the brief", () => {
    const item = recommendation("Fake utility", 4, {
      kind: "utility", plan: "Check A Main for Trapwire before you commit there.",
      self_plan: "Vary where you set your Trapwire around A Main.",
    });
    const selected = selectBriefItems(teamData([item]), "fake-team");
    expect(selected[0].plan).toBe("Check A Main for Trapwire before you commit there.");
    expect(selected[0].self_plan).toBe("Vary where you set your Trapwire around A Main.");
  });

  it("keeps only the highest-scoring other-map item in the brief", () => {
    const onMap = recommendation("On-map signal", 8, { scope: "on_map" });
    const lowerOtherMap = recommendation("Lower cross-map signal", 2, { scope: "other_map", map: "Ascent" });
    const highestOtherMap = recommendation("Highest cross-map signal", 9, { scope: "other_map", map: "Sunset" });
    const fallback = recommendation("Attack observation", 1, { kind: "attack_plan" });

    const items = selectBriefItems(teamData([onMap, lowerOtherMap, highestOtherMap, fallback]), "fake-team");

    expect(items.map((item) => item.title)).toEqual([
      "On-map signal",
      "Highest cross-map signal",
      "Attack observation",
    ]);
    expect(items.filter((item) => item.scope === "other_map")).toHaveLength(1);
  });

  it("caps the brief at three unique items and formats match periods", () => {
    const today = Array.from({ length: 6 }, (_value, index) => recommendation(`Fake ${index}`, 6 - index));
    const items = selectBriefItems(teamData([...today, today[0]]), "fake-team");
    expect(items).toHaveLength(3);
    expect(new Set(items.map((item) => item.title)).size).toBe(3);
    expect(formatMatchPeriod({ start: "2025-01-01", end: "2025-01-01" })).toBe("Matches Jan 2025");
    expect(formatMatchPeriod({ start: "2025-01-01", end: "2025-08-31" })).toBe("Matches Jan 2025 – Aug 2025");
    expect(formatMatchPeriod(null)).toBe("");
  });

  it("formats scope periods and missing metadata", () => {
    expect(formatScope({ matches: 7, start: "2026-02-01", end: "2026-06-30" }, "Haven"))
      .toBe("7 matches on Haven · Feb 2026 – Jun 2026");
    expect(formatScope({ matches: 1, start: "2026-02-01", end: "2026-02-28" }, "Haven"))
      .toBe("1 match on Haven · Feb 2026");
    expect(formatScope({ matches: 0, start: null, end: null }, "Haven"))
      .toBe("0 matches on Haven");
    expect(formatScope(undefined, "Haven")).toBe("");
  });

  it("formats event, series, round, and match-date coverage", () => {
    const coverage: EventCoverage = {
      events: ["VCT Americas Kickoff", "Masters Toronto"],
      series: 1_234,
      rounds: 6_835,
      first_match_date: "2025-01-16",
      last_match_date: "2025-08-31",
    };

    expect(formatGroupCoverage("VCT", coverage)).toBe(
      "VCT: Events VCT Americas Kickoff and Masters Toronto · 1,234 series · 6,835 rounds · Match dates 2025-01-16 to 2025-08-31",
    );
    expect(formatGroupCoverage("VCT", null)).toBe("");
    expect(formatGroupCoverage("VCT", { ...coverage, events: [], series: 0, rounds: 0, first_match_date: null, last_match_date: null })).toBe("");
    expect(formatGroupCoverage("VCT", { ...coverage, events: [], series: 0 })).toBe("VCT: 6,835 rounds · Match dates 2025-01-16 to 2025-08-31");
  });

  it("formats the held-out headline from measured deltas and gates team-specific copy", () => {
    const headline = {
      vct: { model_rate: 0.62, league_rate: 0.5, difference: 0.12, difference_interval: [0.03, 0.2] as [number, number], n: 74 },
      gc: { model_rate: 0.7, league_rate: 0.55, difference: 0.15, difference_interval: [0.04, 0.23] as [number, number], n: 32 },
    };
    expect(formatHeadlineResult(headline)).toBe(
      "Utility reads from earlier matches held in each team's latest match more often than a league baseline: +12.0 pp in VCT (95% CI +3.0 pp to +20.0 pp), +15.0 pp in Game Changers (95% CI +4.0 pp to +23.0 pp).",
    );
    expect(formatHeadlineResult({ ...headline, vct: { ...headline.vct, difference: null } })).toBe("");
    expect(formatHeadlineResult({ ...headline, gc: { ...headline.gc, difference_interval: [null, 0.2] } })).toBe("");
    expect(formatTeamSpecificHeadline({ vct: true, gc: true })).toContain("They are specific to the team");
    expect(formatTeamSpecificHeadline({ vct: true, gc: false })).toBe("");
  });

  it("only displays public-card results with a positive lower bound and lift", () => {
    const positive = { cards: 12, rounds: 31, hit_rate: 0.6, baseline_rate: 0.4, difference: 0.2, difference_interval: [0.05, 0.3] as [number, number] };
    const negative = { ...positive, cards: 4, difference: -0.1, difference_interval: [-0.2, 0.02] as [number, number] };
    const text = formatPublicCardTest({ vct: positive, gc: negative });
    expect(text).toContain("12 cards");
    expect(text).toContain("60.0%");
    expect(text).toContain("+5.0 pp to +30.0 pp");
    expect(text).not.toContain("4 cards");
    expect(formatPublicCardTest({ vct: { ...positive, difference_interval: [0, 0.3] }, gc: negative })).toBe("");
    expect(formatPublicCardTest({ vct: { ...positive, cards: 0 } })).toBe("");
    expect(formatPublicCardTest(undefined)).toBe("");
  });

  it("reports the public-card scope even without a significant result", () => {
    const result = { cards: 7, rounds: 31, hit_rate: null, baseline_rate: null, difference: null,
      difference_interval: [null, null] as [null, null], team_maps: 11, use_today_reads: 15,
      card_rounds: 31, unique_rounds: 22, matches: 4,
      use_today_by_kind: { utility_on_map: 10, utility_other_map: 2, attack_plan: 1, weak_spot: 1, other: 1 } };
    const text = formatPublicCardScope({ vct: { ...result, use_today: result } });
    expect(text).toBe("Public-card test scope: The card test scores Use today reads on the selected map. VCT: 7 of 10 Use today utility reads on the map had a cast in the held-out match; 31 card-rounds over 22 distinct rounds in 4 matches.");
    expect(text).toContain("The card test scores Use today reads on the selected map");
    expect(text).toContain("7 of 10 Use today utility reads on the map had a cast");
    expect(text).not.toContain("Use today held 15 reads:");
    expect(text).not.toContain("team-maps");
    for (const phrase of ["counted, not scored", "on another map", "attack plan", "weak spot"]) expect(text).not.toContain(phrase);
    expect(text).toContain("31 card-rounds over 22 distinct rounds in 4 matches");
    expect(formatPublicCardScope({ vct: { ...result, use_today: { ...result, team_maps: undefined } } })).toContain("Public-card test scope:");
    expect(formatPublicCardScope({ vct: { ...result, use_today: { ...result, use_today_reads: undefined } } })).toBe("");
    expect(formatPublicCardScope({ vct: { ...result, use_today: { ...result, use_today_by_kind: { ...result.use_today_by_kind, attack_plan: undefined } as unknown as typeof result.use_today_by_kind } } })).toBe("");
    expect(formatPublicCardScope({ vct: { ...result, use_today: { ...result, unique_rounds: undefined } } })).toBe("");
    expect(formatPublicCardScope({ vct: { ...result, use_today: { ...result, cards: 0 } } })).toBe("");
    expect(formatPublicCardScope(undefined)).toBe("");
  });

  it("uses singular scope nouns only for exactly one", () => {
    const result = { cards: 1, rounds: 1, hit_rate: null, baseline_rate: null, difference: null,
      difference_interval: [null, null] as [null, null], use_today_reads: 1,
      card_rounds: 1, unique_rounds: 1, matches: 1,
      use_today_by_kind: { utility_on_map: 1, utility_other_map: 0, attack_plan: 0, weak_spot: 2, other: 0 } };
    const text = formatPublicCardScope({ gc: { ...result, use_today: result } });
    expect(text).toContain("1 of 1 Use today utility read on the map had a cast");
    expect(text).not.toContain("Use today held 1 read:");
    expect(text).not.toContain("on another map");
    expect(text).toContain("1 card-round over 1 distinct round in 1 match");
  });

  it("formats eligible selected and first-screen card counts and gates each interval", () => {
    const first = { cards: 8, selected_cards: 10, excluded_no_casts: 2, rounds: 20, hit_rate: 0.65, baseline_rate: 0.35, difference: 0.3, difference_interval: [0.1, 0.4] as [number, number] };
    const second = { ...first, cards: 4, selected_cards: 7, excluded_no_casts: 3, hit_rate: 0.75, baseline_rate: 0.45, difference_interval: [0.15, 0.45] as [number, number] };
    const vct = { ...first, cards: 12, selected_cards: 15, excluded_no_casts: 3, use_today: first };
    const gc = { ...second, cards: 6, selected_cards: 9, use_today: second };
    expect(formatPublicCardTest({ vct, gc })).toContain("12 of 15 selected cards had an eligible cast in the latest match");
    expect(formatPublicCardTest({ vct, gc })).toContain("6 of 9 selected cards had an eligible cast in the latest match");
    const text = formatFirstScreenTest({ vct, gc });
    expect(text).toContain("VCT: 65.0% versus 35.0% league baseline, +30.0 pp (95% CI +10.0 pp to +40.0 pp)");
    expect(text).toContain("8 of 10 Use today cards had an eligible cast in the latest match");
    expect(text).toContain("Game Changers: 75.0% versus 45.0% league baseline, +30.0 pp (95% CI +15.0 pp to +45.0 pp)");
    expect(text).toContain("4 of 7 Use today cards had an eligible cast in the latest match");
    expect(formatFirstScreenTest({ vct: { ...vct, use_today: { ...first, difference_interval: [-0.1, 0.4] } } })).toBe("");
    expect(formatFirstScreenTest({ vct: { ...vct, use_today: { ...first, difference_interval: [0, 0.4] } } })).toBe("");
    expect(formatFirstScreenTest({ vct: { ...vct, use_today: { ...first, cards: 0 } } })).toBe("");
    expect(formatFirstScreenTest({ vct, gc: { ...gc, use_today: { ...second, difference_interval: [null, null] } } })).not.toContain("Game Changers");
    expect(formatFirstScreenTest({ vct: { ...vct, use_today: { ...first, selected_cards: undefined } } })).toContain("8 of 10 Use today cards");
    expect(formatFirstScreenTest(undefined)).toBe("");
    expect(text).toContain("Match test of the Use today reads (picked from earlier matches, scored in each team's latest match):");
  });

  it("links the selected group's eligible utility cards to its match test", () => {
    const result = { cards: 8, rounds: 20, hit_rate: 0.65, baseline_rate: 0.35, difference: 0.3,
      difference_interval: [0.1, 0.4] as [number, number],
      use_today_by_kind: { utility_on_map: 10, utility_other_map: 0, attack_plan: 0, weak_spot: 0, other: 0 } };
    const results = { gc: { ...result, use_today: result } };
    expect(formatTodayTestLink(results, "gc")).toBe("Match test of the Use today reads, Game Changers: 65.0% vs league 35.0%, 8 of 10 on-map utility cards scored in each team's latest match.");
    expect(formatTodayTestLink(results, "vct")).toBe("");
    expect(formatTodayTestLink({ gc: { ...result, use_today: { ...result, difference_interval: [0, 0.4] } } }, "gc")).toBe("");
    expect(formatTodayTestLink({ gc: { ...result, use_today: { ...result, hit_rate: 0.3 } } }, "gc")).toBe("");
    expect(formatTodayTestLink({ gc: { ...result, use_today: { ...result, use_today_by_kind: undefined } } }, "gc")).toBe("");
    expect(formatTodayTestLink(undefined, "gc")).toBe("");
  });
});