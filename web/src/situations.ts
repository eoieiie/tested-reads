import type { MatchScope } from "./data";

export type SituationFilter = {
  side: "attack" | "defence";
  round: "any" | "pistol" | "second" | "gun";
  buy: "any" | "eco" | "force" | "full";
  score: "any" | "ahead" | "tied" | "behind";
  ults: "any" | "0" | "1" | "2+";
};

export const defaultSituation: SituationFilter = { side: "defence", round: "any", buy: "any", score: "any", ults: "any" };
export const situationOptions = {
  side: ["attack", "defence"], round: ["any", "pistol", "second", "gun"],
  buy: ["any", "eco", "force", "full"], score: ["any", "ahead", "tied", "behind"], ults: ["any", "0", "1", "2+"],
} as const;

export type SituationCell = [string, string, string, string, string, number, number, number, number, number, number[], number[], number[], number[]];
export interface SituationCube { dims: string[]; fields: string[]; sites: string[]; cells: SituationCell[]; scope?: MatchScope & { defence: number; attack: number } }
export interface SiteSum { site: string; plants: number; plant_won: number; defuse_begun: number; defused: number }
export interface SituationSum { n: number; won: number; op: number; fk: number; fk_won: number; sites: SiteSum[] }

/** Sum matching team-perspective cells, including unknown categories for any filters. */
export function sumCells(cube: SituationCube | null | undefined, filter: SituationFilter): SituationSum {
  const result: SituationSum = { n: 0, won: 0, op: 0, fk: 0, fk_won: 0, sites: (cube?.sites ?? []).map((site) => ({ site, plants: 0, plant_won: 0, defuse_begun: 0, defused: 0 })) };
  const values = [filter.side, filter.round, filter.buy, filter.score, filter.ults];
  for (const cell of cube?.cells ?? []) {
    if (!values.every((value, index) => value === "any" || value === cell[index])) continue;
    result.n += cell[5]; result.won += cell[6]; result.op += cell[7]; result.fk += cell[8]; result.fk_won += cell[9];
    result.sites.forEach((site, index) => {
      site.plants += cell[10][index] ?? 0; site.plant_won += cell[11][index] ?? 0;
      site.defuse_begun += cell[12][index] ?? 0; site.defused += cell[13][index] ?? 0;
    });
  }
  return result;
}

/** Lower bound of the two-sided 95% Wilson score interval. */
export function wilsonLower(k: number, n: number): number {
  if (n <= 0) return 0;
  const z = 1.96, p = k / n, z2 = z * z;
  return (p + z2 / (2 * n) - z * Math.sqrt((p * (1 - p) + z2 / (4 * n)) / n)) / (1 + z2 / n);
}

/** Rank planted sites by the lower bound of the attacking side's post-plant win rate. */
export function siteRanking(sum: SituationSum, side: SituationFilter["side"]) {
  const total = sum.sites.reduce((n, site) => n + site.plants, 0);
  return sum.sites.map((site) => {
    const wins = side === "defence" ? site.plants - site.plant_won : site.plant_won;
    return { ...site, wins, share: total ? site.plants / total : 0, rate: site.plants ? wins / site.plants : 0,
      ranked: site.plants >= 5, lower: wilsonLower(wins, site.plants) };
  }).sort((a, b) => Number(b.ranked) - Number(a.ranked) || (a.ranked ? b.lower - a.lower : 0) || a.site.localeCompare(b.site));
}

/** Parse and validate the compact, shareable filter representation. */
export function parseSituation(value: string | null): SituationFilter {
  const parts = value?.split(",") ?? [];
  const keys = Object.keys(defaultSituation) as (keyof SituationFilter)[];
  const filter = { ...defaultSituation };
  keys.forEach((key, index) => {
    if ((situationOptions[key] as readonly string[]).includes(parts[index])) Object.assign(filter, { [key]: parts[index] });
  });
  return filter;
}

/** Serialize the five filters in a stable order. */
export function serializeSituation(filter: SituationFilter): string {
  return [filter.side, filter.round, filter.buy, filter.score, filter.ults].join(",");
}