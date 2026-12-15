import type { DataPeriod, EventCoverage, GroupName, HeadlineResult, MatchScope, PublicCardTest, RecommendationItem, TeamMapData, WatchRound } from "./data";
import { featureLabel, formatCount, formatEvidenceRounds, formatPercent, formatPp } from "./format";
import { selectExportedUseToday, type CoachProfile } from "./coach";

/** Limit compact evidence to the first two exported, newest-first rounds. */
export function formatBriefEvidence(rounds: readonly WatchRound[]): string[] {
  return formatEvidenceRounds(rounds.slice(0, 2));
}

/** Describe the actual marker numbers, including gaps in the list. */
export function formatBriefMarkerRange(numbers: number[]): string {
  if (numbers.length < 2) return numbers.join("");
  return numbers.every((number, index) => number === numbers[0] + index)
    ? `${numbers[0]}-${numbers.at(-1)}` : numbers.join(", ");
}

/** Sort Operator positions by count, then by callout name. */
export function sortOperatorSpots(spots: Record<string, number>): [string, number][] {
  return Object.entries(spots).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

/** Group selected cast reads for display without changing their order or identities. */
export function groupTodayItems(items: readonly RecommendationItem[]): { item: RecommendationItem; also: RecommendationItem[] }[] {
  const groups: { item: RecommendationItem; also: RecommendationItem[] }[] = [];
  const bySpot = new Map<string, { item: RecommendationItem; also: RecommendationItem[] }>();
  for (const item of items) {
    const key = item.player && item.spot ? JSON.stringify([item.player.toLowerCase(), item.spot.toLowerCase(), item.scope === "other_map" ? (item.map ?? "").toLowerCase() : "selected"]) : "";
    const existing = key ? bySpot.get(key) : undefined;
    if (existing) existing.also.push(item);
    else {
      const group = { item, also: [] };
      groups.push(group);
      if (key) bySpot.set(key, group);
    }
  }
  return groups;
}

/** Remove historical approach counts from exported plans until data is regenerated. */
export function displayPlan(plan: string | undefined): string {
  return (plan ?? "").replace(/^(Teams attacking .+? reach .+? through .+?|Across the league, attackers reach .+? through .+?) \(\d+ of \d+\): expect /, "$1: expect ");
}

/** Split a conditional plan into its condition and action when possible. */
export function splitPlan(plan: string): RegExpMatchArray | null {
  return plan.match(/^(If .+?,\s+)(.+)$/i);
}

/** Summarize an additional cast with its action rather than its approach. */
export function formatAlsoItem(item: RecommendationItem, selfScout = false): string {
  const ability = item.headline?.startsWith("Cast from ") && item.headline.includes(" · ") ? item.headline.split(" · ").at(-1)! : featureLabel(item.ability ?? "Utility");
  const sentences = displayPlan(selfScout ? item.self_plan ?? item.plan : item.plan).split(/(?<=[.!?])\s+/);
  const action = (!selfScout && item.action) || (sentences.length > 1 ? sentences[1] : /^(?:Teams attacking .+? reach |Across the league, attackers reach |Expect )/i.test(sentences[0]) ? "" : sentences[0]);
  return `Also from ${item.spot}: ${ability} · ${formatPercent(item.rate)} vs league ${formatPercent(item.league_rate)} (${item.k} of ${item.n} rounds).${action ? ` ${action}` : ""}`;
}

export function selectBriefItems(team: TeamMapData, teamSlug: string, profile?: CoachProfile): RecommendationItem[] {
  const source = profile
    ? selectExportedUseToday(team.today, teamSlug, team.map, profile, [...team.utility, ...team.weak_spots, ...team.attack_plan])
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

/** Describe the page's contributing matches, falling back for older exports. */
export function formatScopePeriod(scope?: MatchScope | null, fallback?: DataPeriod | null): string {
  if (!scope) return formatMatchPeriod(fallback);
  const period = scope.start && scope.end
    ? formatMatchPeriod({ start: scope.start, end: scope.end }).replace(/^Matches /, "")
    : "";
  const months = period.split(" – ");
  const range = months[0] === months[1] ? months[0] : period;
  return `${scope.matches} match${scope.matches === 1 ? "" : "es"}${range ? ` · ${range}` : ""}`;
}

/** Describe the contributing matches and their month range. */
export function formatScope(scope: MatchScope | null | undefined, map: string): string {
  if (!scope) return "";
  const period = scope.start && scope.end
    ? formatMatchPeriod({ start: scope.start, end: scope.end }).replace(/^Matches /, "")
    : "";
  const months = period.split(" – ");
  return `${scope.matches} match${scope.matches === 1 ? "" : "es"} on ${map}${period ? ` · ${months[0] === months[1] ? months[0] : period}` : ""}`;
}

export function formatGroupCoverage(group: string, coverage?: EventCoverage | null): string {
  const events = coverage?.events.filter(Boolean) ?? [];
  const eventText = events.length === 1
      ? events[0]
      : `${events.slice(0, -1).join(", ")} and ${events[events.length - 1]}`;
  const dateRange = coverage?.first_match_date && coverage.last_match_date
    ? coverage.first_match_date === coverage.last_match_date
      ? coverage.first_match_date
      : `${coverage.first_match_date} to ${coverage.last_match_date}`
    : "";
  const parts = [events.length ? `Events ${eventText}` : "", coverage?.series ? `${formatCount(coverage.series)} series` : "", coverage?.rounds ? `${formatCount(coverage.rounds)} rounds` : "", dateRange ? `Match dates ${dateRange}` : ""].filter(Boolean);
  return parts.length ? `${group}: ${parts.join(" · ")}` : "";
}

export function formatHeadlineResult(headline: Record<GroupName, HeadlineResult>): string {
  if ([headline.vct, headline.gc].some((result) => result.difference === null || result.difference_interval.some((value) => value === null))) return "";
  const difference = (value: number | null): string => formatPp(value === null ? null : value * 100);
  const interval = (result: HeadlineResult): string =>
    `${difference(result.difference_interval[0])} to ${difference(result.difference_interval[1])}`;
  return `Utility reads from earlier matches held in each team's latest match more often than a league baseline: ${difference(headline.vct.difference)} in VCT (95% CI ${interval(headline.vct)}), ${difference(headline.gc.difference)} in Game Changers (95% CI ${interval(headline.gc)}).`;
}

export function formatPublicCardTest(results?: Partial<Record<GroupName, PublicCardTest>>): string {
  return ([ ["vct", "VCT"], ["gc", "Game Changers"] ] as const).flatMap(([group, label]) => {
    const result = results?.[group];
    if (!result || result.cards <= 0 || result.rounds <= 0 || result.hit_rate === null || result.baseline_rate === null || result.difference === null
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
    if (!result || result.cards <= 0 || result.rounds <= 0 || result.hit_rate === null || result.baseline_rate === null || result.difference === null
      || result.hit_rate <= result.baseline_rate || result.difference_interval[0] === null
      || result.difference_interval[0] <= 0 || result.difference_interval[1] === null) return [];
    const selected = result.selected_cards ?? (result.excluded_no_casts === undefined ? undefined : result.cards + result.excluded_no_casts);
    const eligible = selected === undefined ? "" : `; ${formatCount(result.cards)} of ${formatCount(selected)} Use today cards had an eligible cast in the latest match`;
    return [`${label}: ${(result.hit_rate * 100).toFixed(1)}% versus ${(result.baseline_rate * 100).toFixed(1)}% league baseline, ${formatPp(result.difference * 100)} (95% CI ${formatPp(result.difference_interval[0] * 100)} to ${formatPp(result.difference_interval[1] * 100)})${eligible}`];
  });
  return groups.length ? `Match test of the Use today reads (picked from earlier matches, scored in each team's latest match): ${groups.join("; ")}.` : "";
}

/** Link the selected group's on-map cards to their eligible match test. */
export function formatTodayTestLink(results: Partial<Record<GroupName, PublicCardTest>> | undefined, group: GroupName): string {
  const result = results?.[group]?.use_today;
  const onMap = result?.use_today_by_kind?.utility_on_map;
  if (!result || typeof onMap !== "number" || !Number.isFinite(onMap) || !formatFirstScreenTest({ [group]: results?.[group] })) return "";
  const label = group === "gc" ? "Game Changers" : "VCT";
  return `Match test of the Use today reads, ${label}: ${formatPercent(result.hit_rate, 1)} vs league ${formatPercent(result.baseline_rate, 1)}, ${formatCount(result.cards)} of ${formatCount(onMap)} on-map utility cards scored in each team's latest match.`;
}

/** Describe the denominator and scoring scope even when no rate passes the headline threshold. */
export function formatPublicCardScope(results?: Partial<Record<GroupName, PublicCardTest>>): string {
  const groups = ([ ["vct", "VCT"], ["gc", "Game Changers"] ] as const).flatMap(([group, label]) => {
    const result = results?.[group]?.use_today;
    const kinds = result?.use_today_by_kind;
    if (!result || result.cards <= 0 || !kinds || result.use_today_reads === undefined
      || result.card_rounds === undefined || result.unique_rounds === undefined || result.matches === undefined
      || Object.values(kinds).some((value) => typeof value !== "number")
      || [kinds.utility_on_map, kinds.utility_other_map, kinds.attack_plan, kinds.weak_spot, kinds.other].some((value) => typeof value !== "number")) return [];
    return [`${label}: ${formatCount(result.cards)} of ${formatCount(kinds.utility_on_map)} Use today utility read${kinds.utility_on_map === 1 ? "" : "s"} on the map had a cast in the held-out match; ${formatCount(result.card_rounds)} card-round${result.card_rounds === 1 ? "" : "s"} over ${formatCount(result.unique_rounds)} distinct round${result.unique_rounds === 1 ? "" : "s"} in ${formatCount(result.matches)} match${result.matches === 1 ? "" : "es"}`];
  });
  return groups.length ? `Public-card test scope: The card test scores Use today reads on the selected map. ${groups.join("; ")}.` : "";
}

export function formatTeamSpecificHeadline(headline: Record<GroupName, boolean>): string {
  return headline.vct && headline.gc
    ? "They are specific to the team: with another team's history in place of theirs, the hit rate falls below the league baseline."
    : "";
}