import { describe, expect, it } from "vitest";
import {
  escapeHtml,
  featureLabel,
  formatCardHeadline,
  formatMatchCoverage,
  formatHeldMatch,
  formatCount,
  formatEvidenceRounds,
  formatKn,
  formatPercent,
  formatPp,
  formatRecommendationCount,
  formatRecommendationHeadline,
  formatRecommendationStat,
  formatRoute,
  formatRepresentativeWatchRound,
  formatTime,
  formatWatchRound,
  groupWatchRounds,
  hasTodayItems,
  isBelowRoundThreshold,
  recommendationDetail,
} from "./format";
import { formatTeamSpecificHeadline } from "./brief";
import type { RecommendationItem } from "./data";

describe("display formatting", () => {
  it("groups evidence by opponent, event and map while preserving entry and round order", () => {
    const round = { opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 5, round_number: 12 };
    expect(formatEvidenceRounds([round, { ...round, round_number: 11 }, { ...round, opponent: "Other", round_number: 2 }, { ...round, round_number: 10 }, { ...round, map_number: 4, round_number: 1 }])).toEqual([
      "vs Fake Rival · Fake Event · Map 5 · Rounds 12, 11 and 10",
      "vs Other · Fake Event · Map 5 · Round 2",
      "vs Fake Rival · Fake Event · Map 4 · Round 1",
    ]);
    expect(formatEvidenceRounds([{ ...round, opponent: undefined, event: "" }])).toEqual(["Opponent unavailable · Event unavailable · Map 5 · Round 12"]);
    expect(formatEvidenceRounds([round, { ...round, date: "2025-02-01", round_number: 11 }])).toEqual([
      "vs Fake Rival · Fake Event · Map 5 · Round 12", "vs Fake Rival · Fake Event · Map 5 · Round 11",
    ]);
    expect(formatEvidenceRounds([])).toEqual([]);
  });
  const recommendation = {
    feature: "a40",
    title: "Fallback headline",
    line: "Details",
    use_today: false,
    k: 3,
    n: 5,
    rate: 0.6,
    league_k: 2,
    league_n: 5,
    league_rate: 0.4,
    score: 0,
    watch: [],
  } as RecommendationItem;

  it("formats k/n counts", () => {
    expect(formatKn(7, 12)).toBe("7/12");
    expect(formatCount(4038)).toBe("4,038");
  });

  it("names the conditional denominator for utility reads", () => {
    expect(formatRecommendationCount({ ...recommendation, feature: "c", ability: "turret" })).toEqual({ value: "3 of 5", label: "defence rounds with an early Turret" });
    expect(formatRecommendationCount({ ...recommendation, feature: "c", ability: "zero-point" })).toEqual({ value: "3 of 5", label: "defence rounds with an early ZERO/POINT" });
    expect(formatRecommendationCount({ ...recommendation, feature: "c" })).toEqual({ value: "3 of 5", label: "rounds" });
    expect(formatRecommendationCount({ ...recommendation, feature: "p_util", ability: "turret" })).toEqual({ value: "3 of 5", label: "rounds" });
    expect(formatRecommendationCount({ ...recommendation, feature: "f" })).toEqual({ value: "3 of 5", label: "won" });
    expect(formatRecommendationStat({ ...recommendation, feature: "c", ability: "turret" })).toBe("60% vs league 40% · 3 of 5 defence rounds with an early Turret");
  });

  it("labels cast-from utility by ability and caster position", () => {
    expect(formatCardHeadline({ ...recommendation, feature: "c", headline: "Cast from C Garage · Turret" })).toBe("Turret cast from C Garage");
    expect(formatCardHeadline({ ...recommendation, feature: "f", headline: "Cast from C Garage · Turret" })).toBe("Cast from C Garage · Turret");
    expect(formatCardHeadline({ ...recommendation, feature: "c", headline: "Other utility" })).toBe("Other utility");
    expect(formatCardHeadline({ ...recommendation, feature: "p_util", spot: "B Site", ability: "nanoswarm" })).toBe("Nanoswarm cast from B Site");
    expect(formatCardHeadline({ ...recommendation, feature: "p_util", spot: "B Site", ability: "zero-point" })).toBe("ZERO/POINT cast from B Site");
  });

  it("shows only the measured team-specific conclusion and no table", () => {
    expect(formatTeamSpecificHeadline({ vct: true, gc: true })).toBe(
      "They are specific to the team: with another team's history in place of theirs, the hit rate falls below the league baseline.",
    );
    expect(formatTeamSpecificHeadline({ vct: true, gc: false })).toBe("");
    expect(formatTeamSpecificHeadline({ vct: false, gc: false })).toBe("");
  });

  it("keeps the substitute-history result out of copy unless both checks pass", () => {
    expect(formatTeamSpecificHeadline({ vct: true, gc: true })).toContain("hit rate falls below the league baseline");
    expect(formatTeamSpecificHeadline({ vct: false, gc: true })).not.toContain("history");
    expect(formatTeamSpecificHeadline({ vct: true, gc: false })).not.toContain("history");
  });

  it("formats recommendation headlines, stats, and match coverage", () => {
    expect(formatRecommendationHeadline({ ...recommendation, headline: "Site A light" })).toBe("Site A light");
    expect(formatRecommendationHeadline(recommendation)).toBe("Fallback headline");
    expect(formatRecommendationStat({ ...recommendation, stat: "3/5 · league 40%" })).toBe("60% vs league 40% · 3 of 5 rounds");
    expect(formatRecommendationStat(recommendation)).toBe("60% vs league 40% · 3 of 5 rounds");
    expect(formatRecommendationStat({ ...recommendation, feature: "f" })).toBe("60% vs league 40% · 3 of 5 won");
    expect(formatMatchCoverage(2)).toBe("2 matches");
    expect(formatMatchCoverage(undefined)).toBeNull();
  });

  it("formats match coverage against a valid scope without misrepresenting other counts", () => {
    expect(formatMatchCoverage(6, 7)).toBe("6 of 7 matches");
    expect(formatMatchCoverage(1, 1)).toBe("1 of 1 match");
    expect(formatMatchCoverage(0, 0)).toBe("0 of 0 matches");
    expect(formatMatchCoverage(8, 7)).toBe("8 matches");
    expect(formatMatchCoverage(1)).toBe("1 matches");
    expect(formatMatchCoverage(1, -1)).toBe("1 matches");
    expect(formatMatchCoverage(1, 1.5)).toBe("1 matches");
    expect(formatMatchCoverage(1, NaN)).toBe("1 matches");
    expect(formatMatchCoverage(1, undefined, "Haven")).toBe("1 match on Haven");
    expect(formatMatchCoverage(2, undefined, "Haven")).toBe("2 matches on Haven");
    expect(formatMatchCoverage(0, -1, "Haven")).toBe("0 matches on Haven");
    expect(formatMatchCoverage(8, 7, "Haven")).toBe("8 matches on Haven");
    expect(formatMatchCoverage(1, 1, "Haven")).toBe("1 of 1 match");
    expect(formatMatchCoverage(undefined, undefined, "Haven")).toBeNull();
    expect(formatMatchCoverage(-1, 7)).toBeNull();
    expect(formatMatchCoverage(1.5, 7)).toBeNull();
    expect(formatMatchCoverage(NaN, 7)).toBeNull();
    expect(formatMatchCoverage(undefined, 7)).toBeNull();
  });

  it("formats opponent and league movement routes and omits incomplete routes", () => {
    const item = { ...recommendation, spot: "C Garage", approach: { zone: "Mid Doors", k: 6, n: 11 }, approach_scope: "opponent" as const };
    expect(formatRoute(item, "Fake Team")).toBe("Route in: Mid Doors · 6 of 11 attacker moves into C Garage in Fake Team's defence rounds");
    expect(formatRoute({ ...item, approach_scope: "league" }, "Fake Team")).toBe("Route in: Mid Doors · 6 of 11 attacker moves into C Garage, league-wide");
    expect(formatRoute({ ...item, approach: undefined }, "Fake Team")).toBe("");
    expect(formatRoute({ ...item, approach_scope: undefined }, "Fake Team")).toBe("");
  });

  it("chooses the latest supporting round deterministically without changing the watch list", () => {
    const older = { opponent: "Fake Alpha", event: "Fake Cup", date: "2026-01-01", map_number: 3, round_number: 20 };
    const earlier = { opponent: "Fake Bravo", event: "Fake Cup", date: "2026-02-01", map_number: 2, round_number: 9 };
    const latest = { ...earlier, map_number: 3, round_number: 11 };
    const rounds = [latest, earlier, older];
    expect(formatRepresentativeWatchRound(rounds)).toBe("Seen: vs Fake Bravo · Fake Cup · Map 3 · Round 11");
    expect(formatRepresentativeWatchRound([...rounds])).toBe(formatRepresentativeWatchRound(rounds));
    expect(rounds).toEqual([latest, earlier, older]);
    expect(formatRepresentativeWatchRound([])).toBeNull();
    expect(formatRepresentativeWatchRound([{ ...latest, opponent: undefined, event: "" }])).toBe("Seen: Map 3 · Round 11");
  });

  it("keeps weak-spot counts in the stat rather than repeating them in details", () => {
    expect(recommendationDetail({ ...recommendation, feature: "f", detail: "won 2/5 rounds" })).toBeNull();
    expect(recommendationDetail({ ...recommendation, detail: "Useful context" })).toBe("Useful context");
    expect(recommendationDetail(recommendation)).toBe("Details");
  });

  it("shows the Use today block only when there are items", () => {
    expect(hasTodayItems([])).toBe(false);
    expect(hasTodayItems([recommendation])).toBe(true);
  });

  it("does not add validation-status labels to recommendation headlines", () => {
    const passing = { ...recommendation, passes: true, validated: true };
    const unvalidated = { ...recommendation, title: "Unvalidated", passes: false, validated: false };
    const notPassing = { ...recommendation, title: "Not passing", passes: false, validated: true };
    const insufficient = { ...recommendation, title: "Insufficient", passes: true, validated: true, baseline: "insufficient" as const };

    const headlines = [passing, unvalidated, notPassing, insufficient].map(formatRecommendationHeadline);
    expect(headlines).toHaveLength(4);
    expect(headlines).toEqual(["Fallback headline", "Unvalidated", "Not passing", "Insufficient"]);
    expect(headlines.join(" ")).not.toContain("Not passed");
    expect(headlines.join(" ")).not.toContain("Not built");
  });

  it("omits descriptive and league-common labels from visible card text", () => {
    const descriptive = {
      ...recommendation,
      passes: true,
      validated: true,
      descriptive: true,
      team_specific: false,
      note: "Also common in the league",
    };

    const headline = formatRecommendationHeadline(descriptive);
    expect(headline).toBe("Fallback headline");
    expect(headline).not.toContain("Descriptive");
    expect(headline).not.toContain("Also common");
  });

  it("does not append insufficient-baseline copy to the card statistic", () => {
    const stat = formatRecommendationStat({
      ...recommendation,
      baseline: "insufficient",
    });

    expect(stat).toBe("60% vs league 40% · 3 of 5 rounds");
    expect(stat).not.toContain("Baseline");
  });

  it("formats the new card content with escaping and without validation styling", () => {
    const item: RecommendationItem = {
      ...recommendation,
      headline: "Site <A>",
      side: "their_attack",
      plan: "Fake suggestion",
    };

    expect(escapeHtml(formatRecommendationHeadline(item))).toBe("Site &lt;A&gt;");
    expect(formatRecommendationStat(item)).toBe("60% vs league 40% · 3 of 5 rounds");
    expect(escapeHtml(item.plan!)).toBe("Fake suggestion");
    expect(formatRecommendationHeadline(item)).not.toContain("Not validated");
    expect(formatRecommendationHeadline(item)).not.toContain("Descriptive");
  });

  it("does not label selected patterns as league-common", () => {
    const headline = formatRecommendationHeadline({ ...recommendation, team_specific: false });
    expect(headline).not.toContain("Also common in the league");
    expect(headline).not.toContain("look like the league");
  });

  it("labels an unavailable held-out match as only one match", () => {
    expect(formatHeldMatch(0, 0)).toBe("");
    expect(formatHeldMatch(2, 5)).toBe("Held in latest match 2/5");
  });

  it("formats rates and unavailable values", () => {
    expect(formatPercent(0.625)).toBe("63%");
    expect(formatPercent(0.625, 1)).toBe("62.5%");
    expect(formatPercent(-0.0004, 1)).toBe("0.0%");
    expect(formatPercent(null)).toBe("—");
  });

  it("formats signed percentage-point deltas", () => {
    expect(formatPp(2.35)).toBe("+2.4 pp");
    expect(formatPp(-1.25)).toBe("-1.3 pp");
    expect(formatPp(0)).toBe("0.0 pp");
    expect(formatPp(-0.04)).toBe("0.0 pp");
    expect(formatPp(0.04)).toBe("0.0 pp");
    expect(formatPp(undefined)).toBe("—");
  });

  it("keeps observation timing in the measured headline without league-like summaries", () => {
    expect(formatRecommendationHeadline({ ...recommendation, headline: "A Link · Recon Bolt by 0:20" })).toBe("A Link · Recon Bolt by 0:20");
    expect(formatRecommendationHeadline(recommendation)).not.toContain("look like the league");
    expect(formatRecommendationHeadline(recommendation)).not.toContain("At 0:40");
    expect(formatRecommendationHeadline(recommendation)).not.toContain("Not validated");
  });

  it("formats seconds as m:ss", () => {
    expect(formatTime(0)).toBe("0:00");
    expect(formatTime(65)).toBe("1:05");
    expect(formatTime(-3)).toBe("0:00");
  });

  it("formats watch references with actual UTC clocks and measured timing", () => {
    const round = { opponent: "Fake Bravo", event: "Fake Event", date: "2026-01-01", map: "Lotus", map_number: 2, round_number: 14, t: 20, round_start_utc: "21:14" };
    expect(formatWatchRound(round, "c")).toEqual({
      main: "Lotus · Map 2 · Round 14 · cast 20 s after barriers drop",
      meta: "vs Fake Bravo · Fake Event · 2026-01-01 · round start 21:14 UTC",
    });
    expect(formatWatchRound({ ...round, round_start_utc: undefined }, "a40").main).toContain("20 s after barriers drop");
    expect(formatWatchRound({ ...round, round_start_utc: undefined }, "a40").meta).not.toContain("round start");
    expect(formatWatchRound({ ...round, date: "2026-01-01T22:00:00Z" }, "c").meta).toContain("2026-01-01 · round start");
    expect(formatWatchRound({ ...round, t: 7 }, "c").main).toContain("cast 7 s after barriers drop");
    expect(formatWatchRound({ ...round, t: 0 }, "p_util").main).toContain("cast 0 s after barriers drop");
    expect(formatWatchRound({ ...round, t: -3 }, "c").main).toContain("cast 3 s before barriers drop");
    expect(formatWatchRound({ ...round, t: undefined }, "c").main).toBe("Lotus · Map 2 · Round 14");
    expect(formatWatchRound({ ...round, t: -3 }, "a40").main).toContain("before barriers drop");
  });

  it("groups each match separately and keeps the newest matches first", () => {
    const round = { opponent: "Fake", event: "Event", date: "2026-01-02", map_number: 1, round_number: 2 };
    const old = { ...round, date: "2026-01-01", match_group: 3 };
    const first = { ...round, match_group: 1 };
    const second = { ...round, match_group: 2 };
    const another = { ...first, round_number: 1 };
    expect(groupWatchRounds([old, first, second, another])).toEqual([[first, another], [second], [old]]);
    expect(groupWatchRounds([{ ...round }, { ...round, round_number: 1 }])).toHaveLength(1);
    expect(groupWatchRounds([])).toEqual([]);
  });

  it("labels recommendation features and readable unknown IDs", () => {
    expect(featureLabel("a")).toBe("Attack plan");
    expect(featureLabel("c")).toBe("Utility to clear");
    expect(featureLabel("f")).toBe("Weak spot");
    expect(featureLabel("new_feature-id")).toBe("New Feature Id");
  });

  it("uses the eight-round grey threshold", () => {
    expect(isBelowRoundThreshold(7)).toBe(true);
    expect(isBelowRoundThreshold(8)).toBe(false);
  });

  it("escapes text before inserting it into HTML", () => {
    expect(escapeHtml(`<A title="x">O'Neil & Co</A>`)).toBe("&lt;A title=&quot;x&quot;&gt;O&#39;Neil &amp; Co&lt;/A&gt;");
  });
});