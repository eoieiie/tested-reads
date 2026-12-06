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

export function partitionRecommendations(items: RecommendationItem[]): {
  passing: RecommendationItem[];
  unvalidated: RecommendationItem[];
  insufficient: RecommendationItem[];
} {
  return {
    passing: items.filter(
      (item) => item.passes === true && item.validated === true && item.baseline !== "insufficient",
    ),
    unvalidated: items.filter((item) => item.validated === false && item.baseline !== "insufficient"),
    insufficient: items.filter((item) => item.baseline === "insufficient"),
  };
}

export function formatRecommendationRow(
  item: RecommendationItem,
  itemKey: string,
  selected: boolean,
  unvalidated: boolean,
  watchPanel = "",
): string {
  const selectedClass = selected ? " selected" : "";
  const validationClass = unvalidated ? " unvalidated-item" : "";
  const descriptiveClass = item.descriptive ? " descriptive" : "";
  const side = item.side ? `<span>${item.side === "their_attack" ? "Their attack" : "Their defence"}</span>` : "";
  const baseline = item.baseline === "insufficient" ? `<span class="baseline-status">Baseline insufficient</span>` : "";
  const scope = item.descriptive
    ? "Descriptive"
    : item.scope === "all_maps"
      ? "All maps"
      : item.scope === "other_map"
        ? item.map ?? "Other map"
        : "";
  const common = item.team_specific === false ? "Also common in the league" : "";
  const detail = item.detail || item.line ? `<p class="recommendation-detail">${escapeHtml(item.detail ?? item.line)}</p>` : "";
  return `<article class="recommendation-row${validationClass}${selectedClass}${descriptiveClass}" data-action="select-item" data-item="${escapeHtml(itemKey)}">
    <button class="line-button item-line" data-action="select-item" data-item="${escapeHtml(itemKey)}">${escapeHtml(formatRecommendationHeadline(item))}</button>
    <div class="row-stats"><strong>${escapeHtml(formatRecommendationStat(item))}</strong>${side}${baseline}${scope ? `<span>${escapeHtml(scope)}</span>` : ""}${common ? `<span>${common}</span>` : ""}</div>
    ${item.plan ? `<p class="recommendation-plan">${escapeHtml(item.plan)}</p>` : ""}
    ${detail}
    <button class="text-button" data-action="watch" data-item="${escapeHtml(itemKey)}">Rounds to watch</button>
    ${watchPanel}
  </article>`;
}

export function formatHeldMatch(k: number, n: number): string {
  return n > 0 ? `Held in latest match ${formatKn(k, n)}` : "Only one match";
}

export function formatPercent(rate: number | null | undefined, digits = 0): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) {
    return "—";
  }
  return `${(rate * 100).toFixed(digits)}%`;
}

export function formatPp(points: number | null | undefined): string {
  if (points === null || points === undefined || !Number.isFinite(points)) {
    return "—";
  }
  const sign = points > 0 ? "+" : "";
  return `${sign}${points.toFixed(1)} pp`;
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