import type { RecommendationItem, RosterHabit, RosterPlayer, TeamMapData } from "./data";
import { featureLabel, formatKn } from "./format";
import { displayPlan, formatBriefEvidence } from "./brief";

export type PlayerLine =
  | { kind: "utility"; map: string; item: RecommendationItem }
  | { kind: "operator"; map: string; site: string; spot: string; k: number; n: number }
  | { kind: "habit"; habit: RosterHabit };

/** Describe a measured defensive habit consistently across player views. */
export function formatHabitLine(habit: { zone: string; label: string; k: number; n: number; map?: string }, selectedMap: string): string {
  const timing = habit.label.match(/^Defence at (\d+:\d{2})$/i);
  const description = timing ? `Defence at ${habit.zone} ${Number(timing[1].slice(2))} s after barriers drop` : `Holds ${habit.zone} on defence`;
  const map = habit.map && habit.map.toLowerCase() !== selectedMap.toLowerCase() ? ` · ${featureLabel(habit.map)}` : "";
  return `${description} · ${formatKn(habit.k, habit.n)} defence rounds with a position sample${map}`;
}

/** Prefer the selected map, falling back to the best-covered available map. */
export function playerMap(player: RosterPlayer, map: string): string | null {
  if (player.lanes[map]) return map;
  return Object.keys(player.lanes).sort((a, b) => player.lanes[b].n - player.lanes[a].n || a.localeCompare(b))[0] ?? null;
}

/** Identify the site prefix in an exported callout or lane. */
export function spotSite(spot: string): string | null {
  const match = spot.trim().match(/^(mid|[abc])(?:\b|$)/i);
  return match ? match[1].toLowerCase() === "mid" ? "Mid" : match[1].toUpperCase() : null;
}

/** Return habits visible in the selected detail view. */
export function visibleHabits(player: RosterPlayer, map: string, allMaps = false): RosterHabit[] {
  return player.habits.filter((habit) => habit.n >= 8 && (allMaps || habit.map.toLowerCase() === map.toLowerCase()));
}

/** Use the calendar day after the last match rather than the viewer's current date. */
export function nextGoalDate(lastMatch: string | null | undefined): string {
  if (!lastMatch || !/^\d{4}-\d{2}-\d{2}$/.test(lastMatch)) return "";
  const date = new Date(`${lastMatch}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return "";
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

/** Use the latest match contributing to this habit, not another map's later match. */
export function habitDataThrough(habit: RosterHabit, lastMatch?: string | null): string | null {
  return habit.series.map((series) => series.date.slice(0, 10)).filter((date) => /^\d{4}-\d{2}-\d{2}$/.test(date))
    .sort().at(-1) ?? lastMatch ?? null;
}

/** Find the same selected-map opponent risk used in a player's brief. */
export function playerRisk(player: RosterPlayer, map: string, data?: TeamMapData): RecommendationItem | undefined {
  const lane = player.lanes[map];
  if (!lane || lane.n <= 0 || lane.share < 0.3) return undefined;
  const laneSite = spotSite(lane.site);
  if (!data || !laneSite || data.map.toLowerCase() !== map.toLowerCase()) return undefined;
  const candidates = [...(data.today ?? []), ...(data.utility ?? [])];
  return candidates.find((item) => item.side === "their_defence" && item.scope !== "other_map"
    && (!item.map || item.map.toLowerCase() === map.toLowerCase()) && item.n > 0
    && [item.site, item.spot, item.layer?.spot?.name, item.title].some((spot) => spot && spotSite(spot) === laneSite));
}

/** Summarize the selected map's lane and its matching opponent risk. */
export function playerBrief(player: RosterPlayer, map: string, data?: TeamMapData): { label: string; text: string }[] {
  const lane = player.lanes[map];
  if (!lane || lane.n <= 0 || lane.share < 0.3) return [];
  const qualifier = lane.share < 0.5 ? `Most used lane · ${Math.round(lane.share * 100)}% · ` : "";
  const result = [{ label: "Your lane", text: `${qualifier}${lane.site} · ${Math.round(lane.share * lane.n)}/${lane.n} attack rounds` }];
  const risk = playerRisk(player, map, data);
  if (risk) {
    const spot = risk.spot ?? risk.layer?.spot?.name;
    const location = spot && !risk.title.toLowerCase().includes(spot.toLowerCase()) ? ` · ${spot}` : "";
    result.push({ label: "Their risk", text: `${risk.title}${location} · ${risk.k}/${risk.n}` });
    if (risk.plan) result.push({ label: "Today", text: displayPlan(risk.plan).trim() });
    const rounds = formatBriefEvidence(risk.watch ?? []);
    if (rounds.length) result.push({ label: "Rounds", text: rounds.join("; ") });
  }
  return result;
}

/** Explain missing selected-map lane or opponent setup independently of habits. */
export function playerStatus(player: RosterPlayer, map: string, _lines: { label: string; text: string }[]): string {
  const lane = player.lanes[map];
  if (!lane || lane.n <= 0) return "";
  if (lane.share < 0.3) return `Lane varies on ${featureLabel(map)}: each lane appears in less than 30% of attack rounds.`;
  return "";
}

/** Select up to three numeric lines using the lane map and selected-map habits. */
export function playerLines(player: RosterPlayer, selectedMap: string, opponents: Record<string, TeamMapData>): PlayerLine[] {
  const lines: PlayerLine[] = [];
  const map = playerMap(player, selectedMap);
  const laneSite = map ? spotSite(player.lanes[map].site) : null;
  const data = map ? opponents[map] : undefined;
  if (map && laneSite && data) {
    const candidates = [...data.utility, ...data.today];
    const best = candidates.filter((item) => item.side === "their_defence" && item.scope !== "other_map"
      && item.agent && item.ability && item.spot && item.n > 0 && spotSite(item.spot) === laneSite)
      .sort((a, b) => b.score - a.score || b.n - a.n || a.title.localeCompare(b.title))[0];
    if (best) lines.push({ kind: "utility", map, item: best });
    const window = data.operator?.position_windows.t10;
    const spots = Object.entries(window?.spots ?? {}).filter(([name, count]) => spotSite(name) === laneSite && count > 0)
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    const k = spots.reduce((sum, [, count]) => sum + count, 0);
    if (spots.length && window && window.n > 0 && k >= 8 && player.lanes[map].n > 0 && player.lanes[map].share >= 0.3) lines.push({ kind: "operator", map, site: laneSite, spot: spots[0][0], k, n: window.n });
  }
  const habit = visibleHabits(player, selectedMap)
    .sort((a, b) => b.k / b.n - a.k / a.n || b.n - a.n || a.key.localeCompare(b.key))[0];
  if (habit) lines.push({ kind: "habit", habit });
  return lines;
}