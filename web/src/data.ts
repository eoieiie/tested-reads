export type DataRoot = "data" | "data-fake";
export type GroupName = "vct" | "gc";

export interface MapEntry {
  map: string;
  def_rounds: number;
}

export interface TeamEntry {
  team: string;
  slug: string;
  maps: MapEntry[];
}

export interface ValidationMetric {
  model_rate: number | null;
  baseline_rate: number | null;
  difference_interval: [number | null, number | null];
  n: number;
}

export interface ValidationGroup {
  a40?: ValidationMetric;
  c?: ValidationMetric;
  f?: ValidationMetric;
  habits_strong?: ValidationMetric;
  not_built?: string[];
}

export interface IndexData {
  generated_at: string;
  groups: Record<GroupName, TeamEntry[]>;
  validation: Record<GroupName, ValidationGroup>;
}

export interface WatchRound {
  event: string;
  date: string;
  map_number: number;
  round_number: number;
  t: number;
  note: string;
}

export interface RecommendationItem {
  feature: string;
  title: string;
  line: string;
  validated?: boolean;
  use_today: boolean;
  k: number;
  n: number;
  rate: number;
  league_k: number;
  league_n: number;
  league_rate: number;
  score: number;
  watch: WatchRound[];
  site_attack_stats?: {
    team_k: number;
    team_n: number;
    team_rate: number;
    league_k: number;
    league_n: number;
    league_rate: number;
  };
}

export interface Habit {
  player: string;
  agent: string;
  zone: string;
  k: number;
  n: number;
  share: number;
  label: "Strong" | "Lean" | "Changes often" | string;
  held_k: number;
  held_n: number;
  vs_league_pp: number;
}

export interface PlayerCard {
  player: string;
  agent: string;
  window: string;
  top_zone: string;
  k: number;
  n: number;
  share: number;
  vs_league_pp: number;
  held_k: number;
  held_n: number;
}

export interface TeamMapData {
  team: string;
  map: string;
  group: GroupName;
  def_rounds: number;
  today: RecommendationItem[];
  attack_plan: RecommendationItem[];
  utility: RecommendationItem[];
  weak_spots: RecommendationItem[];
  habits: Habit[];
  players: PlayerCard[];
}

export type DensityCell = [number, number, number];

export interface MapMarker {
  name?: string;
  letter?: string;
  u: number;
  v: number;
}

export interface MapData {
  map: string;
  grid: number;
  cells: DensityCell[];
  sites: MapMarker[];
  zones: MapMarker[];
  callouts: MapMarker[];
}

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export function loadIndex(root: DataRoot): Promise<IndexData> {
  return fetchJson<IndexData>(`./${root}/index.json`);
}

export function loadTeamMap(
  root: DataRoot,
  teamSlug: string,
  map: string,
): Promise<TeamMapData> {
  return fetchJson<TeamMapData>(`./${root}/teams/${teamSlug}/${map}.json`);
}

export function loadMap(root: DataRoot, map: string): Promise<MapData> {
  return fetchJson<MapData>(`./${root}/maps/${map}.json`);
}