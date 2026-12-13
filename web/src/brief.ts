import type { DataPeriod, EventCoverage, GroupName, HeadlineResult, PublicCardTest, RecommendationItem, TeamMapData } from "./data";
import { formatCount, formatPp } from "./format";
import { selectExportedUseToday, type CoachProfile } from "./coach";

export function selectBriefItems(team: TeamMapData, profile?: CoachProfile): RecommendationItem[] {
  const source = profile
    ? selectExportedUseToday(team.today, team.team, team.map, profile, [...team.utility, ...team.weak_spots, ...team.attack_plan])
    : team.today;
  const uniqueItems = source.filter((item, index) =>
    source.findIndex((candidate) =>
      `${candidate.feature}|${candidate.scope === "other_map" ? `${candidate.map ?? ""}|` : ""}${candidate.title}`
      === `${item.feature}|${item.scope === "other_map" ? `${item.map ?? ""}|` : ""}${item.title}`,
    ) === index,
  );
  const bestOtherMapItem = uniqueItems
    .filter((item) => item.scope === "other_map")
    .sort((left, right) => right.score - left.score)[0];
  let includedOtherMap = false;
  const cappedItems = uniqueItems.flatMap((item) => {
    if (item.scope !== "other_map") return [item];
    if (includedOtherMap || !bestOtherMapItem) return [];
    includedOtherMap = true;
    return [bestOtherMapItem];
  });
  return cappedItems.slice(0, 3);
}

export function formatMatchPeriod(period?: DataPeriod | null): string {
  if (!period?.start || !period.end) return "";
  const formatter = new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  const start = formatter.format(new Date(`${period.start}T00:00:00Z`));
  const end = formatter.format(new Date(`${period.end}T00:00:00Z`));
  return period.start === period.end ? `Matches ${start}` : `Matches ${start} – ${end}`;
}

export function formatGroupCoverage(group: string, coverage?: EventCoverage | null): string {
  const events = coverage?.events.filter(Boolean) ?? [];
  const eventText = events.length === 0
    ? "—"
    : events.length === 1
      ? events[0]
      : `${events.slice(0, -1).join(", ")} and ${events[events.length - 1]}`;
  const dateRange = coverage?.first_match_date && coverage.last_match_date
    ? coverage.first_match_date === coverage.last_match_date
      ? coverage.first_match_date
      : `${coverage.first_match_date} to ${coverage.last_match_date}`
    : "—";
  return `${group}: Events ${eventText} · ${formatCount(coverage?.series ?? 0)} series · ${formatCount(coverage?.rounds ?? 0)} rounds · Match dates ${dateRange}`;
}

export function formatHeadlineResult(headline: Record<GroupName, HeadlineResult>): string {
  const difference = (value: number | null): string => formatPp(value === null ? null : value * 100);
  const interval = (result: HeadlineResult): string =>
    `${difference(result.difference_interval[0])} to ${difference(result.difference_interval[1])}`;
  return `Utility reads from earlier matches held in each team's latest match more often than a league baseline: ${difference(headline.vct.difference)} in VCT (95% CI ${interval(headline.vct)}), ${difference(headline.gc.difference)} in Game Changers (95% CI ${interval(headline.gc)}).`;
}

export function formatPublicCardTest(results?: Partial<Record<GroupName, PublicCardTest>>): string {
  return ([ ["vct", "VCT"], ["gc", "Game Changers"] ] as const).flatMap(([group, label]) => {
    const result = results?.[group];
    if (!result || result.hit_rate === null || result.baseline_rate === null || result.difference === null
      || result.hit_rate <= result.baseline_rate || result.difference_interval[0] === null
      || result.difference_interval[0] <= 0 || result.difference_interval[1] === null) return [];
    const selected = result.selected_cards ?? (result.excluded_no_casts === undefined ? undefined : result.cards + result.excluded_no_casts);
    const eligible = selected === undefined ? "" : `; ${formatCount(result.cards)} of ${formatCount(selected)} selected cards had an eligible cast in the latest match`;
    return [`Public-card test, ${label}: ${formatCount(result.cards)} cards, ${formatCount(result.rounds)} rounds (card-rounds); ${(result.hit_rate * 100).toFixed(1)}% hit rate versus ${(result.baseline_rate * 100).toFixed(1)}% league baseline, ${formatPp(result.difference * 100)} (95% CI ${formatPp(result.difference_interval[0] * 100)} to ${formatPp(result.difference_interval[1] * 100)})${eligible}.`];
  }).join(" ");
}

export function formatFirstScreenTest(results?: Partial<Record<GroupName, PublicCardTest>>): string {
  const groups = ([ ["vct", "VCT"], ["gc", "Game Changers"] ] as const).flatMap(([group, label]) => {
    const result = results?.[group]?.use_today;
    if (!result || result.hit_rate === null || result.baseline_rate === null || result.difference === null
      || result.hit_rate <= result.baseline_rate || result.difference_interval[0] === null
      || result.difference_interval[0] <= 0 || result.difference_interval[1] === null) return [];
    const selected = result.selected_cards ?? (result.excluded_no_casts === undefined ? undefined : result.cards + result.excluded_no_casts);
    const eligible = selected === undefined ? "" : `; ${formatCount(result.cards)} of ${formatCount(selected)} first-screen cards had an eligible cast in the latest match`;
    return [`${label}: ${(result.hit_rate * 100).toFixed(1)}% versus ${(result.baseline_rate * 100).toFixed(1)}% league baseline, ${formatPp(result.difference * 100)} (95% CI ${formatPp(result.difference_interval[0] * 100)} to ${formatPp(result.difference_interval[1] * 100)})${eligible}`];
  });
  return groups.length ? `First-screen test: Use today cards picked from earlier matches held in the team's latest match: ${groups.join("; ")}.` : "";
}

export function formatTeamSpecificHeadline(headline: Record<GroupName, boolean>): string {
  return headline.vct && headline.gc
    ? "They are specific to the team: with another team's history in place of theirs, the hit rate falls below the league baseline."
    : "";
}