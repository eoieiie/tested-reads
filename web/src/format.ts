import type { RecommendationItem } from "./data";

const featureLabels: Record<string, string> = {
  a: "Attack plan",
  a40: "Attack plan",
  c: "Utility to clear",
  f: "Weak spot",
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

export function formatRecommendationStat(item: RecommendationItem): string {
  return item.stat ?? formatKn(item.k, item.n);
}

export function formatMatchCoverage(seen?: number, total?: number): string | null {
  if (
    seen === undefined
    || total === undefined
    || !Number.isInteger(seen)
    || !Number.isInteger(total)
    || seen < 0
    || total < 0
  ) {
    return null;
  }
  return `seen in ${seen} of ${total} matches`;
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