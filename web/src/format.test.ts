import { describe, expect, it } from "vitest";
import {
  escapeHtml,
  featureLabel,
  formatMatchCoverage,
  formatHeldMatch,
  formatKn,
  formatPercent,
  formatPp,
  formatRecommendationHeadline,
  formatRecommendationRow,
  formatRecommendationStat,
  formatTime,
  hasTodayItems,
  isBelowRoundThreshold,
  partitionRecommendations,
} from "./format";
import type { RecommendationItem } from "./data";

describe("display formatting", () => {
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
  });

  it("formats recommendation headlines, stats, and match coverage", () => {
    expect(formatRecommendationHeadline({ ...recommendation, headline: "Site A light" })).toBe("Site A light");
    expect(formatRecommendationHeadline(recommendation)).toBe("Fallback headline");
    expect(formatRecommendationStat({ ...recommendation, stat: "3/5 · league 40%" })).toBe("3/5 · league 40%");
    expect(formatRecommendationStat(recommendation)).toBe("3/5");
    expect(formatMatchCoverage(2, 4)).toBe("seen in 2 of 4 matches");
    expect(formatMatchCoverage(undefined, 4)).toBeNull();
  });

  it("shows the Use today block only when there are items", () => {
    expect(hasTodayItems([])).toBe(false);
    expect(hasTodayItems([recommendation])).toBe(true);
  });

  it("separates validated passing items from unvalidated recommendations", () => {
    const passing = { ...recommendation, passes: true, validated: true };
    const unvalidated = { ...recommendation, title: "Unvalidated", passes: false, validated: false };
    const notPassing = { ...recommendation, title: "Not passing", passes: false, validated: true };
    const insufficient = { ...recommendation, title: "Insufficient", passes: true, validated: true, baseline: "insufficient" as const };

    expect(partitionRecommendations([passing, unvalidated, notPassing, insufficient] as RecommendationItem[])).toEqual({
      passing: [passing],
      unvalidated: [unvalidated],
      insufficient: [insufficient],
    });
  });

  it("labels recommendations with insufficient league samples", () => {
    const row = formatRecommendationRow({
      ...recommendation,
      baseline: "insufficient",
    }, "a|baseline", false, false);

    expect(row).toContain("Baseline insufficient");
  });

  it("formats selectable recommendation rows with escaping and validation styling", () => {
    const row = formatRecommendationRow({
      ...recommendation,
      headline: "Site A",
      side: "their_attack",
      plan: "Fake suggestion",
    }, "a|<>", true, true, "<aside>Watch details</aside>");

    expect(row).toContain('class="recommendation-row unvalidated-item selected"');
    expect(row).toContain('data-item="a|&lt;&gt;"');
    expect(row).toContain("Site A");
    expect(row).toContain("Their attack");
    expect(row).toContain("Watch details");
  });

  it("labels validated team patterns that are also common in the league", () => {
    const row = formatRecommendationRow({
      ...recommendation,
      team_specific: false,
    }, "a|league", false, false);

    expect(row).toContain("Also common in the league");
    const specific = formatRecommendationRow(recommendation, "a|specific", false, false);
    expect(specific).not.toContain("Also common in the league");
  });

  it("labels an unavailable held-out match as only one match", () => {
    expect(formatHeldMatch(0, 0)).toBe("Only one match");
    expect(formatHeldMatch(2, 5)).toBe("Held in latest match 2/5");
  });

  it("formats rates and unavailable values", () => {
    expect(formatPercent(0.625)).toBe("63%");
    expect(formatPercent(0.625, 1)).toBe("62.5%");
    expect(formatPercent(null)).toBe("—");
  });

  it("formats signed percentage-point deltas", () => {
    expect(formatPp(2.35)).toBe("+2.4 pp");
    expect(formatPp(-1.25)).toBe("-1.3 pp");
    expect(formatPp(0)).toBe("0.0 pp");
    expect(formatPp(undefined)).toBe("—");
  });

  it("formats seconds as m:ss", () => {
    expect(formatTime(0)).toBe("0:00");
    expect(formatTime(65)).toBe("1:05");
    expect(formatTime(-3)).toBe("0:00");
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