import type { SituationCube } from "./situations";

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

export interface DataPeriod {
  start: string;
  end: string;
}

export interface MatchScope {
  matches: number;
  start: string | null;
  end: string | null;
}

export interface EventCoverage {
  events: string[];
  series: number;
  rounds: number;
  first_match_date: string | null;
  last_match_date: string | null;
}

export interface HeadlineResult {
  model_rate: number | null;
  league_rate: number | null;
  difference: number | null;
  difference_interval: [number | null, number | null];
  n: number;
}

export interface PublicCardTest {
  cards: number;
  selected_cards?: number;
  excluded_no_casts?: number;
  team_maps?: number;
  use_today_reads?: number;
  use_today_by_kind?: { utility_on_map: number; utility_other_map: number; attack_plan: number; weak_spot: number; other: number };
  card_rounds?: number;
  unique_rounds?: number;
  matches?: number;
  rounds: number;
  hit_rate: number | null;
  baseline_rate: number | null;
  difference: number | null;
  difference_interval: [number | null, number | null];
  use_today?: PublicCardTest;
}

export interface ValidationMetric {
  model_rate: number | null;
  baseline_rate: number | null;
  difference_interval: [number | null, number | null];
  n: number;
  passed?: boolean;
}

export interface ValidationFeature extends ValidationMetric {
  base_n?: number;
  team_specific?: boolean;
  team_specific_check?: {
    real_edge: number | null;
    other_team_edge: number | null;
    difference: number | null;
    difference_interval: [number | null, number | null];
    placebo_rate?: number | null;
    league_rate?: number | null;
  };
}

export interface ValidationGroup {
  a40?: ValidationMetric;
  c?: ValidationMetric;
  f?: ValidationMetric;
  habits_strong?: ValidationMetric;
  features?: Record<string, ValidationFeature>;
  passed?: string[];
  use_today_features?: string[];
  measured?: number;
  not_built?: string[];
}

export interface IndexData {
  generated_at: string;
  coverage: Record<GroupName, EventCoverage>;
  headline: Record<GroupName, HeadlineResult>;
  public_card_test?: Partial<Record<GroupName, PublicCardTest>>;
  team_specific_headline: Record<GroupName, boolean>;
  team_specific_other_history_mean_rate: Record<GroupName, number | null>;
  groups: Record<GroupName, TeamEntry[]>;
  default?: { team: string; map: string } | null;
  cloud9_opponents?: string[];
  players?: Partial<Record<GroupName, string>>;
  method: string;
}

export interface RosterHabit {
  key: string;
  map: string;
  agent: string;
  zone: string;
  label: string;
  k: number;
  n: number;
  league_rate: number | null;
  by_event: { event: string; k: number; n: number }[];
  series: { date: string; event: string; k: number; n: number }[];
}

export interface AttackLane {
  site: string;
  n: number;
  share: number;
}

export interface RosterPlayer {
  player: string;
  agents: string[];
  lanes: Record<string, AttackLane>;
  habits: RosterHabit[];
  last_match?: string | null;
  defence_samples?: Record<string, number>;
}

export interface PlayerRoster {
  group: GroupName;
  team: string;
  roster: RosterPlayer[];
  scope?: MatchScope;
}

export interface WatchRound {
  match_group?: number;
  opponent?: string;
  event: string;
  date: string;
  map?: string;
  map_number: number;
  round_number: number;
  t?: number;
  round_start_utc?: string;
  note?: string;
}

export interface RecommendationItem {
  feature: string;
  kind?: "attack_plan" | "utility" | "weak_spot" | "habit" | string;
  title: string;
  line: string;
  detail?: string;
  side?: "their_defence" | "their_attack";
  headline?: string;
  stat?: string;
  plan?: string;
  action?: string;
  passes?: boolean;
  validated?: boolean;
  baseline?: "available" | "insufficient";
  use_today: boolean;
  matches_seen?: number;
  k: number;
  n: number;
  rate: number;
  league_k: number;
  league_n: number;
  league_rate: number;
  score: number;
  watch: WatchRound[];
  layer?: MapLayer | null;
  site?: string;
  spot?: string;
  approach?: { zone: string; k: number; n: number };
  approach_k?: number;
  approach_n?: number;
  approach_scope?: "opponent" | "league";
  scope?: "on_map" | "all_maps" | "other_map" | string;
  map?: string;
  descriptive?: boolean;
  team_specific?: boolean;
  note?: string;
  player?: string;
  agent?: string;
  ability?: string;
  window?: "0-20" | "20-40";
  self_headline?: string;
  self_plan?: string;
  site_attack_stats?: {
    team_k: number;
    team_n: number;
    team_rate: number;
    league_k: number;
    league_n: number;
    league_rate: number;
  };
}

export interface MapLayer {
  name?: string;
  grid: number;
  cells: DensityCell[];
  spot: { u: number; v: number; name: string } | null;
  site: string | null;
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
  league_rate?: number;
  map?: string;
  team?: string;
  league_k?: number;
  league_n?: number;
  baseline?: "available" | "insufficient";
}

export interface PlayerCard {
  player: string;
  agent: string;
  window: string;
  top_zone: string;
  k: number;
  n: number;
  share: number;
  league_rate: number;
  league_n: number;
  vs_league_pp: number;
  held_k: number;
  held_n: number;
}

export interface TeamMapData {
  team: string;
  map: string;
  group: GroupName;
  def_rounds: number;
  data_period?: DataPeriod | null;
  self_scout?: boolean;
  today: RecommendationItem[];
  attack_plan: RecommendationItem[];
  utility: RecommendationItem[];
  weak_spots: RecommendationItem[];
  habits: Habit[];
  habit_items?: RecommendationItem[];
  players: PlayerCard[];
  operator?: OperatorSummary;
  operator_scope?: MatchScope & { rounds: number };
  operator_all_maps_scope?: MatchScope & { rounds: number };
  situations?: SituationCube;
  comps?: { agents: string[]; played: number; won: number }[];
}

export interface TeamProfile {
  scope?: MatchScope;
  map_pool: Record<string, { played: number; won: number }>;
  after_timeout: { n: number; won: number };
  league_after_timeout: { n: number; won: number };
  veto?: { bans: Record<string, number>; picks: Record<string, number>; veto_series: number };
}

export interface OperatorSummary {
  defence_rounds: { operator_k: number; operator_n: number };
  holders: { player: string; agent: string; rounds: number; share: number }[];
  position_windows: Record<string, { n: number; spots: Record<string, number> }>;
  forward: Record<string, { k: number; n: number }>;
  main_holder: { name: string; agent: string; k: number; n: number } | null;
  others_k: number;
  fallback?: "all_maps";
  all_maps?: OperatorSummary;
  note: string;
  layers?: Record<string, MapLayer>;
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
  league_situations?: Partial<Record<GroupName, SituationCube | null>>;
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

export async function loadIndex(root: DataRoot): Promise<IndexData> {
  const index = await fetchJson<IndexData>(`./${root}/index.json`);
  // A group without a measured card test is exported with an empty result.
  const tests = index.public_card_test;
  if (tests) for (const group of Object.keys(tests) as GroupName[]) if (!tests[group]?.cards) delete tests[group];
  return index;
}

export async function loadTeamMap(
  root: DataRoot,
  teamSlug: string,
  map: string,
): Promise<TeamMapData> {
  const data = await fetchJson<TeamMapData>(`./${root}/teams/${teamSlug}/${map}.json`);
  // A team without an Operator round on the map is exported with an empty operator object.
  if (data.operator && !data.operator.defence_rounds) delete data.operator;
  return data;
}

export function loadMap(root: DataRoot, map: string): Promise<MapData> {
  return fetchJson<MapData>(`./${root}/maps/${map}.json`);
}

export function loadRoster(root: DataRoot, path: string): Promise<PlayerRoster> {
  return fetchJson<PlayerRoster>(`./${root}/${path.replace(/^\/?(?:data|data-fake)\//, "")}`);
}