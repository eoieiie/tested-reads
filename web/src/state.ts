import type { IndexData } from "./data";

export type TimeWindow = "0-20" | "20-40";
export type TabId = "attack_plan" | "utility" | "weak_spots" | "habits" | "players";

export interface AppState {
  team: string;
  map: string;
  t: TimeWindow;
  tab: TabId;
  item: string;
  notice: string;
}

const tabs: TabId[] = ["attack_plan", "utility", "weak_spots", "habits", "players"];

export function parseUrlState(search: string, index: IndexData): AppState {
  const params = new URLSearchParams(search);
  const teams = [...index.groups.vct, ...index.groups.gc];
  const preferred = teams.find((entry) => entry.slug === index.default?.team)
    ?? index.groups.vct[0]
    ?? index.groups.gc[0];
  const requestedTeam = params.get("team");
  const teamEntry = teams.find((entry) => entry.slug === requestedTeam) ?? preferred;
  const notices: string[] = [];

  if (requestedTeam && !teams.some((entry) => entry.slug === requestedTeam)) {
    notices.push("Invalid team; showing the default team.");
  }

  const requestedMap = params.get("map");
  const defaultMap = teamEntry?.slug === index.default?.team ? index.default?.map : undefined;
  const mapEntry = teamEntry?.maps.find((entry) => entry.map === requestedMap)
    ?? teamEntry?.maps.find((entry) => entry.map === defaultMap)
    ?? teamEntry?.maps[0];
  if (requestedMap && !teamEntry?.maps.some((entry) => entry.map === requestedMap)) {
    notices.push("Invalid map; showing the default map for this team.");
  }

  const requestedTime = params.get("t");
  const time: TimeWindow = requestedTime === null
    ? "0-20"
    : requestedTime === "0-20" || requestedTime === "20-40"
      ? requestedTime
      : "20-40";
  if (requestedTime && requestedTime !== "0-20" && requestedTime !== "20-40") {
    notices.push("Invalid time window; showing 20–40 s.");
  }

  const requestedTab = params.get("tab");
  const tab = tabs.find((candidate) => candidate === requestedTab) ?? "attack_plan";
  if (requestedTab && !tabs.includes(requestedTab as TabId)) {
    notices.push("Invalid tab; showing Attack plan.");
  }

  return {
    team: teamEntry?.slug ?? "",
    map: mapEntry?.map ?? "",
    t: time,
    tab,
    item: params.get("item") ?? "",
    notice: notices.join(" "),
  };
}

export function serializeUrlState(state: AppState, search: string): string {
  const params = new URLSearchParams(search);
  params.set("team", state.team);
  params.set("map", state.map);
  params.set("t", state.t);
  params.set("tab", state.tab);
  if (state.item) {
    params.set("item", state.item);
  } else {
    params.delete("item");
  }
  return `?${params.toString()}`;
}