import type { RecommendationItem, WatchRound } from "./data";

const featureLabels: Record<string, string> = {
  a: "Attack plan",
  a40: "Attack plan",
  c: "Utility to clear",
  f: "Weak spot",
  "zero-point": "ZERO/POINT",
  gravnet: "GravNet",
};

export function formatKn(k: number, n: number): string {
  return `${k}/${n}`;
}

export function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

export function formatRecommendationHeadline(item: RecommendationItem): string {
  return item.headline ?? item.title;
}

/** Label utility reads by the caster's observed position. */
export function formatCardHeadline(item: RecommendationItem): string {
  const headline = formatRecommendationHeadline(item);
  const cast = headline.match(/^Cast from (.+?) · (.+)$/);
  if (["c", "p_util"].includes(item.feature) && cast) return `${cast[2]} cast from ${cast[1]}`;
  if (["c", "p_util"].includes(item.feature) && item.spot && item.ability) {
    return `${featureLabel(item.ability)} cast from ${item.spot}`;
  }
  return headline;
}

/** Name the rounds counted by a recommendation's denominator. */
export function formatRecommendationCount(item: RecommendationItem): { value: string; label: string } {
  return {
    value: `${item.k} of ${item.n}`,
    label: item.feature === "f" ? "won" : item.feature === "c" && item.ability ? `defence rounds with an early ${featureLabel(item.ability)}` : "rounds",
  };
}

export function formatRecommendationStat(item: RecommendationItem): string {
  const count = formatRecommendationCount(item);
  return `${formatPercent(item.rate)} vs league ${formatPercent(item.league_rate)} · ${count.value} ${count.label}`;
}

/** Describe the measured attacker movement into a utility cast-from spot. */
export function formatRoute(item: RecommendationItem, team: string): string {
  if (!item.approach || !item.spot || !item.approach_scope) return "";
  const { zone, k, n } = item.approach;
  const scope = item.approach_scope === "league" ? "league-wide" : `${team}${team.endsWith("s") ? "'" : "'s"} defence rounds`;
  return `Route in: ${zone} · ${item.approach_k ?? k} of ${item.approach_n ?? n} attacker moves into ${item.spot}${item.approach_scope === "league" ? "," : " in"} ${scope}`;
}

export function recommendationDetail(item: RecommendationItem): string | null {
  return item.feature === "f" ? null : item.detail ?? item.line;
}

export function formatMatchCoverage(seen?: number, total?: number, map?: string): string | null {
  if (
    seen === undefined
    || !Number.isInteger(seen)
    || seen < 0
  ) {
    return null;
  }
  if (total !== undefined && Number.isInteger(total) && total >= 0 && seen <= total) {
    return `${seen} of ${total} ${total === 1 ? "match" : "matches"}`;
  }
  if (map) return `${seen} ${seen === 1 ? "match" : "matches"} on ${map}`;
  return `${seen} matches`;
}

export function hasTodayItems<T>(items: readonly T[]): boolean {
  return items.length > 0;
}

export function formatHeldMatch(k: number, n: number): string {
  return n > 0 ? `Held in latest match ${formatKn(k, n)}` : "";
}

export function formatPercent(rate: number | null | undefined, digits = 0): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) {
    return "—";
  }
  const rounded = Number((rate * 100).toFixed(digits));
  return `${rounded.toFixed(digits)}%`;
}

export function formatPp(points: number | null | undefined): string {
  if (points === null || points === undefined || !Number.isFinite(points)) {
    return "—";
  }
  const rounded = Number(points.toFixed(1));
  const sign = rounded > 0 ? "+" : "";
  return `${sign}${rounded.toFixed(1)} pp`;
}

export function formatTime(seconds: number): string {
  const safeSeconds = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(safeSeconds / 60);
  const remainder = String(safeSeconds % 60).padStart(2, "0");
  return `${minutes}:${remainder}`;
}

export function formatWatchRound(round: WatchRound, feature: string): { main: string; meta: string } {
  const prefix = ["c", "p_util"].includes(feature) ? "cast " : feature === "f" ? "opening duel " : "";
  const moment = typeof round.t === "number" && Number.isFinite(round.t)
    ? `${prefix}${round.t < 0 ? `${Math.abs(round.t)} s before` : `${round.t} s after`} barriers drop`
    : "";
  return {
    main: [round.map, `Map ${round.map_number}`, `Round ${round.round_number}`, moment].filter(Boolean).join(" · "),
    meta: [round.opponent ? `vs ${round.opponent}` : "", round.event, round.date.replace(/^(\d{4}-\d{2}-\d{2})T.*/, "$1"), round.round_start_utc ? `round start ${round.round_start_utc} UTC` : ""].filter(Boolean).join(" · "),
  };
}

/** Format compact evidence references, grouping rounds from the same match map. */
export function formatEvidenceRounds(rounds: readonly WatchRound[]): string[] {
  const groups = new Map<string, WatchRound[]>();
  for (const round of rounds) {
    const key = JSON.stringify([round.opponent ?? "", round.event, round.match_group ?? round.date, round.map_number]);
    const group = groups.get(key) ?? [];
    group.push(round);
    groups.set(key, group);
  }
  return [...groups.values()].map((group) => {
    const first = group[0];
    const numbers = group.map((round) => String(round.round_number));
    const label = numbers.length === 1 ? `Round ${numbers[0]}` : `Rounds ${numbers.slice(0, -1).join(", ")} and ${numbers.at(-1)}`;
    return `${first.opponent ? `vs ${first.opponent}` : "Opponent unavailable"} · ${first.event || "Event unavailable"} · Map ${first.map_number} · ${label}`;
  });
}

/** Format the first supporting round; the export orders these newest first. */
export function formatRepresentativeWatchRound(rounds: readonly WatchRound[]): string | null {
  const round = rounds[0];
  if (!round) return null;
  return `Seen: ${[round.opponent ? `vs ${round.opponent}` : "", round.event, `Map ${round.map_number}`, `Round ${round.round_number}`].filter(Boolean).join(" · ")}`;
}

/** Group round references by match, ordered from newest to oldest. */
export function groupWatchRounds(rounds: WatchRound[]): WatchRound[][] {
  const groups = new Map<string, WatchRound[]>();
  for (const round of rounds) {
    const key = round.match_group === undefined
      ? JSON.stringify([round.opponent, round.event, round.date]) : `group:${round.match_group}`;
    const group = groups.get(key) ?? [];
    group.push(round);
    groups.set(key, group);
  }
  return [...groups.values()].sort((a, b) => b[0].date.localeCompare(a[0].date)
    || (a[0].match_group ?? 0) - (b[0].match_group ?? 0));
}

export function featureLabel(feature: string): string {
  return featureLabels[feature] ?? feature.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function isBelowRoundThreshold(n: number): boolean {
  return n < 8;
}

export function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => {
    switch (character) {
      case "&": return "&amp;";
      case "<": return "&lt;";
      case ">": return "&gt;";
      case '"': return "&quot;";
      default: return "&#39;";
    }
  });
}