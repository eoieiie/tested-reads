import type { DataPeriod, EventCoverage, RecommendationItem, TeamMapData } from "./data";

export function selectBriefItems(team: TeamMapData): RecommendationItem[] {
  const allItems = [...team.attack_plan, ...team.utility, ...team.weak_spots, ...team.today];
  const uniqueItems = allItems.filter((item, index) =>
    allItems.findIndex((candidate) => `${candidate.feature}|${candidate.title}` === `${item.feature}|${item.title}`) === index,
  );
  const validatedOnMap = uniqueItems
    .filter((item) =>
      item.passes === true
      && item.validated === true
      && item.descriptive !== true
      && item.scope !== "all_maps"
      && item.scope !== "other_map"
      && Boolean(item.layer),
    )
    .sort((left, right) => right.score - left.score);
  const included = new Set(validatedOnMap.map((item) => `${item.feature}|${item.title}`));
  const filled = team.today.filter((item) => {
    const key = `${item.feature}|${item.title}`;
    if (included.has(key)) return false;
    included.add(key);
    return true;
  });
  return [...validatedOnMap, ...filled].slice(0, 5);
}

export function formatDataPeriod(period?: DataPeriod | null): string {
  if (!period?.start || !period.end) return "Period not available";
  return period.start === period.end ? period.start : `${period.start} to ${period.end}`;
}

export function formatGroupCoverage(group: string, coverage?: EventCoverage | null): string {
  const events = coverage?.events.filter(Boolean) ?? [];
  const eventText = events.length === 0
    ? "Event coverage unavailable"
    : events.length === 1
      ? events[0]
      : `${events.slice(0, -1).join(", ")} and ${events[events.length - 1]}`;
  return `${group}: ${eventText} (${formatDataPeriod(coverage?.data_period)})`;
}