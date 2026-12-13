import type { RecommendationItem, RosterHabit, RosterPlayer, TeamMapData } from "./data";
import { featureLabel, formatKn } from "./format";

export type PlayerLine =
  | { kind: "utility"; map: string; item: RecommendationItem }
  | { kind: "operator"; map: string; spot: string; k: number; n: number }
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
    const spot = Object.entries(window?.spots ?? {}).filter(([name, count]) => spotSite(name) === laneSite && count > 0)
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0];
    if (spot && window && window.n > 0) lines.push({ kind: "operator", map, spot: spot[0], k: spot[1], n: window.n });
  }
  const habit = visibleHabits(player, selectedMap)
    .sort((a, b) => b.k / b.n - a.k / a.n || b.n - a.n || a.key.localeCompare(b.key))[0];
  if (habit) lines.push({ kind: "habit", habit });
  return lines;
}