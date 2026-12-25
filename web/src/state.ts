import type { IndexData } from "./data";
import { parseSituation, serializeSituation, type SituationFilter } from "./situations";

export type TimeWindow = "0-20" | "20-40";
export type TabId = "attack_plan" | "utility" | "weak_spots" | "habits" | "players";
export type ViewId = "today" | "attack" | "utility" | "situations" | "pool" | "habits" | "players" | "operator" | "brief";

export interface AppState {
  team: string;
  map: string;
  t: TimeWindow;
  tab: TabId;
  view?: ViewId;
  item: string;
  notice: string;
  sit?: SituationFilter;
}

const tabs: TabId[] = ["attack_plan", "utility", "weak_spots", "habits", "players"];

/** One regulation half. A first map with no more defence rounds than this has at most one earlier match to read. */
const ONE_HALF_ROUNDS = 12;

/** Open the default team on its default map and any other team on its first map, or on its most played map when the first has one half of defence rounds or less. */
export function openingMap(index: IndexData, team?: { slug: string; maps: { map: string; def_rounds: number }[] }): string {
  if (!team?.maps.length) return "";
  const preset = team.slug === index.default?.team ? index.default?.map : undefined;
  if (team.maps.some((entry) => entry.map === preset)) return preset!;
  const first = team.maps[0];
  return first.def_rounds > ONE_HALF_ROUNDS ? first.map : [...team.maps].sort((a, b) => b.def_rounds - a.def_rounds)[0].map;
}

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
  const mapEntry = teamEntry?.maps.find((entry) => entry.map === requestedMap)
    ?? teamEntry?.maps.find((entry) => entry.map === openingMap(index, teamEntry));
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

  const views: ViewId[] = ["today", "attack", "utility", "situations", "pool", "habits", "players", "operator", "brief"];
  const requestedView = params.get("view");
  const legacyView: Record<TabId, ViewId> = { attack_plan: "attack", utility: "utility", weak_spots: "habits", habits: "habits", players: "players" };
  const view = views.find((candidate) => candidate === requestedView) ?? (requestedTab ? legacyView[tab] : "today");
  return {
    team: teamEntry?.slug ?? "",
    map: mapEntry?.map ?? "",
    t: time,
    tab,
    view,
    item: params.get("item") ?? "",
    notice: notices.join(" "),
    ...(params.has("sit") ? { sit: parseSituation(params.get("sit")) } : {}),
  };
}

export function serializeUrlState(state: AppState, search: string): string {
  const params = new URLSearchParams(search);
  params.set("team", state.team);
  params.set("map", state.map);
  params.set("t", state.t);
  params.set("tab", state.tab);
  if (state.view) params.set("view", state.view);
  if (state.sit) params.set("sit", serializeSituation(state.sit));
  else params.delete("sit");
  if (state.item) {
    params.set("item", state.item);
  } else {
    params.delete("item");
  }
  return `?${params.toString()}`;
}