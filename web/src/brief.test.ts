import { describe, expect, it } from "vitest";
import type { EventCoverage, RecommendationItem, TeamMapData } from "./data";
import { formatDataPeriod, formatGroupCoverage, selectBriefItems } from "./brief";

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
  it("puts the strongest validated on-map layers first, then fills from Use today, up to five", () => {
    const layer = { grid: 10, cells: [], spot: null, site: null };
    const best = recommendation("Validated layer", 4, { layer, scope: "on_map" });
    const second = recommendation("Second layer", 2, { layer, scope: "on_map" });
    const filler = recommendation("Filled item", 10, { passes: false, validated: false, layer: null });
    const extra = recommendation("Not in today", 20, { layer, scope: "on_map" });
    const team = teamData([best, second, filler], [extra]);

    expect(selectBriefItems(team).map((item) => item.title)).toEqual([
      "Not in today",
      "Validated layer",
      "Second layer",
      "Filled item",
    ]);
    expect(selectBriefItems(team)).toHaveLength(4);
  });

  it("caps the brief at five unique items and handles absent data periods", () => {
    const today = Array.from({ length: 6 }, (_value, index) => recommendation(`Fake ${index}`, 6 - index));
    const items = selectBriefItems(teamData([...today, today[0]]));
    expect(items).toHaveLength(5);
    expect(new Set(items.map((item) => item.title)).size).toBe(5);
    expect(formatDataPeriod({ start: "2026-01-01", end: "2026-01-01" })).toBe("2026-01-01");
    expect(formatDataPeriod({ start: "2026-01-01", end: "2026-02-01" })).toBe("2026-01-01 to 2026-02-01");
    expect(formatDataPeriod(null)).toBe("Period not available");
  });

  it("formats event coverage and its group date range", () => {
    const coverage: EventCoverage = {
      events: ["VCT Americas Kickoff", "Masters Toronto"],
      data_period: { start: "2025-01-16", end: "2025-08-31" },
    };

    expect(formatGroupCoverage("VCT", coverage)).toBe(
      "VCT: VCT Americas Kickoff and Masters Toronto (2025-01-16 to 2025-08-31)",
    );
    expect(formatGroupCoverage("Game Changers", null)).toBe(
      "Game Changers: Event coverage unavailable (Period not available)",
    );
  });
});