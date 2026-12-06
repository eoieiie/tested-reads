import type { GroupName, RecommendationItem, ValidationGroup } from "./data";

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

export function formatTeamSpecificConclusion(validation: Record<GroupName, ValidationGroup>): string {
  const groups: [GroupName, string][] = [["vct", "VCT"], ["gc", "Game Changers"]];
  const signals: [string, string][] = [
    ["a40", "Attack plan (0:40)"],
    ["c", "Utility"],
    ["f", "Weak spots"],
  ];
  const kept = signals.flatMap(([feature, label]) => {
    const passedGroups = groups
      .filter(([group]) => validation[group].features?.[feature]?.team_specific === true)
      .map(([, groupLabel]) => groupLabel);
    return passedGroups.length ? [`${label} (${passedGroups.join(", ")})`] : [];
  });
  return kept.length
    ? `Only these signals kept their edge when we swapped in another team's history: ${kept.join("; ")}.`
    : "No signals kept their edge when we swapped in another team's history.";
}

export function formatTeamSpecificTable(validation: Record<GroupName, ValidationGroup>): string {
  const labels: Record<string, string> = {
    a40: "Attack plan (0:40)",
    c: "Utility",
    f: "Weak spots",
  };
  const groups: [GroupName, string][] = [["vct", "VCT"], ["gc", "Game Changers"]];
  const rows = groups.flatMap(([group, groupLabel]) =>
    Object.entries(labels).map(([feature, label]) => {
      const metric = validation[group].features?.[feature];
      const interval = metric?.difference_interval ?? [null, null];
      const hasEdge = metric?.model_rate !== null && metric?.model_rate !== undefined
        && metric?.baseline_rate !== null && metric?.baseline_rate !== undefined;
      const edgeText = hasEdge
        ? `${formatPp((metric.model_rate! - metric.baseline_rate!) * 100)} [${formatPp(interval[0] === null ? null : interval[0] * 100)}, ${formatPp(interval[1] === null ? null : interval[1] * 100)}]`
        : "—";
      const status = metric?.team_specific === undefined
        ? "Not available"
        : metric.team_specific ? "Passed" : "Not passed";
      return `<tr><td>${groupLabel}</td><td>${label}</td><td>${edgeText}</td><td>${status}</td></tr>`;
    }),
  ).join("");
  return `<table class="validation-table team-specific-table"><thead><tr><th>Group</th><th>Signal</th><th>Held-out edge vs league (95% interval)</th><th>Placebo check</th></tr></thead><tbody>${rows}</tbody></table>`;
}

export function formatUtilityPlaceboSentence(
  placeboRate: number | null | undefined,
  leagueRate: number | null | undefined,
): string | null {
  if (
    placeboRate === null || placeboRate === undefined || !Number.isFinite(placeboRate)
    || leagueRate === null || leagueRate === undefined || !Number.isFinite(leagueRate)
  ) {
    return null;
  }
  const rates = `(${formatPercent(placeboRate, 1)} vs ${formatPercent(leagueRate, 1)})`;
  if (placeboRate < leagueRate) {
    return `With another team's history, utility predictions do worse than the league average ${rates}, so the gap to the placebo is larger than the edge over the league; we report the edge over the league.`;
  }
  return `With another team's history, utility predictions do not do worse than the league average ${rates}; we report the edge over the league.`;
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
  descriptive: RecommendationItem[];
  unvalidated: RecommendationItem[];
  insufficient: RecommendationItem[];
} {
  return {
    passing: items.filter(
      (item) => item.passes === true && item.validated === true && item.baseline !== "insufficient" && item.descriptive !== true,
    ),
    descriptive: items.filter((item) => item.descriptive === true && item.baseline !== "insufficient"),
    unvalidated: items.filter((item) => item.validated === false && item.baseline !== "insufficient" && item.descriptive !== true),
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
  const common = item.team_specific === false ? item.note ?? "Also common in the league" : "";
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

export function formatTimedSummary(summary: string, time: string): string {
  return summary && time ? `At ${time}, ${summary}` : summary;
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