import { describe, expect, it } from "vitest";
import { defaultSituation, parseSituation, serializeSituation, siteRanking, sumCells, wilsonLower, type SituationCube } from "./situations";

const cube: SituationCube = { dims: [], fields: [], sites: ["A", "B", "C"], cells: [
  ["defence", "gun", "full", "behind", "2+", 10, 4, 3, 5, 2, [6, 4, 0], [1, 2, 0], [3, 1, 0], [1, 1, 0]],
  ["defence", "pistol", "pistol", "tied", "?", 5, 3, 0, 2, 2, [0, 5, 0], [0, 4, 0], [0, 2, 0], [0, 1, 0]],
  ["attack", "gun", "full", "behind", "1", 7, 5, 1, 3, 3, [5, 0, 2], [4, 0, 2], [1, 0, 1], [0, 0, 0]],
] };

describe("situations", () => {
  it("sums each field and includes unknown categories with any filters", () => {
    expect(sumCells(cube, defaultSituation)).toEqual({ n: 15, won: 7, op: 3, fk: 7, fk_won: 4, sites: [
      { site: "A", plants: 6, plant_won: 1, defuse_begun: 3, defused: 1 },
      { site: "B", plants: 9, plant_won: 6, defuse_begun: 3, defused: 2 },
      { site: "C", plants: 0, plant_won: 0, defuse_begun: 0, defused: 0 },
    ] });
    expect(sumCells(cube, { ...defaultSituation, round: "gun", buy: "full", score: "behind", ults: "2+" }).n).toBe(10);
    expect(sumCells(cube, { ...defaultSituation, buy: "eco" }).n).toBe(0);
    expect(sumCells(null, defaultSituation).sites).toEqual([]);
  });
  it("calculates Wilson bounds and ranks eligible attacking results first", () => {
    expect(wilsonLower(0, 0)).toBe(0);
    expect(wilsonLower(5, 10)).toBeCloseTo(0.2366, 4);
    const ranking = siteRanking(sumCells(cube, defaultSituation), "defence");
    expect(ranking.map((site) => site.site)).toEqual(["A", "B", "C"]);
    expect(ranking[0]).toMatchObject({ wins: 5, plants: 6, share: 0.4, ranked: true });
    const attack = siteRanking(sumCells(cube, { ...defaultSituation, side: "attack" }), "attack");
    expect(attack.map((site) => site.site)).toEqual(["A", "B", "C"]);
    expect(attack[0].wins).toBe(4);
    expect(attack[2].ranked).toBe(false);
    const ties = siteRanking({ n: 10, won: 5, op: 0, fk: 0, fk_won: 0, sites: [
      { site: "B", plants: 5, plant_won: 3, defuse_begun: 0, defused: 0 },
      { site: "A", plants: 5, plant_won: 3, defuse_begun: 0, defused: 0 },
    ] }, "attack");
    expect(ties.map((site) => site.site)).toEqual(["A", "B"]);
  });
  it("round trips validated filters and defaults invalid values", () => {
    const filter = { ...defaultSituation, round: "second" as const, ults: "2+" as const };
    expect(parseSituation(serializeSituation(filter))).toEqual(filter);
    expect(parseSituation("bad,bad,bad,bad,bad")).toEqual(defaultSituation);
  });
});