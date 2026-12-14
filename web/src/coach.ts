import { abilityClass, type AbilityClass } from "./abilities";
import type { RecommendationItem } from "./data";
import { situationOptions, type SituationFilter } from "./situations";

export const COACH_STORAGE_KEY = "tested-reads:coach";
const QUESTION_STORAGE_KEY = "tested-reads:coach-question";

export type PrepFirst = "utility" | "weak_spots" | "attack_plan" | "habits" | "operator";
export type CoachVerdict = "useful" | "not_useful" | "known";
export type CoachRating = Exclude<CoachVerdict, "known"> | "known" | null;
export type CoachWindow = "0-20" | "20-40";
export type CoachFacets = {
  kind: string;
  ability_class: AbilityClass;
  side?: string;
  window?: CoachWindow;
  scope: "on_map" | "other_map";
  map?: string;
};

export interface CoachEvent {
  key: string;
  verdict: CoachVerdict;
  facets: CoachFacets;
  t: number;
}

export interface CoachGoal {
  player: string;
  habit_key: string;
  target_date: string;
  created_at: string;
}

export interface CoachProfile {
  version: 1;
  prep_first: PrepFirst | null;
  events: CoachEvent[];
  pins: string[];
  hidden?: string[];
  notes: Record<string, string>;
  goals: CoachGoal[];
  situations?: { name: string; filter: SituationFilter }[];
}

export interface CoachStorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface CoachStore {
  get(): CoachProfile;
  save(profile: CoachProfile): void;
  isPersistent(): boolean;
  questionDone(): boolean;
  dismissQuestion(): void;
  reset(): void;
}

const prepChoices: PrepFirst[] = ["utility", "weak_spots", "attack_plan", "habits", "operator"];
const verdicts: CoachVerdict[] = ["useful", "not_useful", "known"];
const windows: CoachWindow[] = ["0-20", "20-40"];
const facetStrength: Record<keyof CoachFacets, number> = {
  kind: 0.6,
  ability_class: 0.5,
  window: 0.3,
  side: 0.3,
  scope: 0.2,
  map: 0.3,
};

function emptyProfile(): CoachProfile {
  return { version: 1, prep_first: null, events: [], pins: [], hidden: [], notes: {}, goals: [] };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isPrepFirst(value: unknown): value is PrepFirst {
  return typeof value === "string" && prepChoices.includes(value as PrepFirst);
}

function kindForPrep(prepFirst: PrepFirst): string {
  return prepFirst === "weak_spots" ? "weak_spot" : prepFirst === "habits" ? "habit" : prepFirst;
}

function isFacets(value: unknown): value is CoachFacets {
  if (!isRecord(value)) return false;
  if (typeof value.kind !== "string" || typeof value.ability_class !== "string") return false;
  if (!("recon trap suppress other".split(" ").includes(value.ability_class))) return false;
  if (value.scope !== "on_map" && value.scope !== "other_map") return false;
  if (value.side !== undefined && typeof value.side !== "string") return false;
  if (value.window !== undefined && !windows.includes(value.window as CoachWindow)) return false;
  if (value.map !== undefined && typeof value.map !== "string") return false;
  return true;
}

function validateProfile(value: unknown): CoachProfile {
  if (!isRecord(value) || value.version !== 1) throw new TypeError("not a Tested Reads coach file");
  if (value.prep_first !== null && !isPrepFirst(value.prep_first)) throw new TypeError("not a Tested Reads coach file");
  if (!Array.isArray(value.events) || !Array.isArray(value.pins) || (value.goals !== undefined && !Array.isArray(value.goals)) || !isRecord(value.notes)) {
    throw new TypeError("not a Tested Reads coach file");
  }
  const events = value.events.map((event): CoachEvent => {
    if (!isRecord(event)
      || typeof event.key !== "string"
      || !verdicts.includes(event.verdict as CoachVerdict)
      || !isFacets(event.facets)
      || typeof event.t !== "number"
      || !Number.isFinite(event.t)) {
      throw new TypeError("not a Tested Reads coach file");
    }
    return { key: event.key, verdict: event.verdict as CoachVerdict, facets: { ...event.facets }, t: event.t };
  });
  const goals = (value.goals ?? []) as unknown[];
  if (value.situations !== undefined && (!Array.isArray(value.situations) || value.situations.length > 8
    || !value.situations.every((entry) => isRecord(entry) && typeof entry.name === "string" && isRecord(entry.filter)
      && Object.keys(entry.filter).length === 5
      && (Object.keys(situationOptions) as (keyof SituationFilter)[]).every((key) =>
        (situationOptions[key] as readonly unknown[]).includes((entry.filter as Record<string, unknown>)[key]))))) {
    throw new TypeError("not a Tested Reads coach file");
  }
  if (!value.pins.every((pin) => typeof pin === "string")
    || (value.hidden !== undefined && (!Array.isArray(value.hidden) || !value.hidden.every((key) => typeof key === "string")))
    || !goals.every((goal) => isRecord(goal) && typeof goal.player === "string" && typeof goal.habit_key === "string"
      && typeof goal.target_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(goal.target_date)
      && typeof goal.created_at === "string" && goal.created_at.length > 0)
    || Object.values(value.notes).some((note) => typeof note !== "string")) {
    throw new TypeError("not a Tested Reads coach file");
  }
  return {
    version: 1,
    prep_first: value.prep_first as PrepFirst | null,
    events,
    pins: (value.pins as string[]).filter((pin) => !(value.hidden as string[] | undefined)?.includes(pin)),
    hidden: [...(value.hidden as string[] | undefined ?? [])],
    notes: { ...value.notes } as Record<string, string>,
    goals: (goals as CoachGoal[]).map((goal) => ({ ...goal })),
    ...(value.situations !== undefined ? { situations: (value.situations as NonNullable<CoachProfile["situations"]>).map((entry) => ({ name: entry.name, filter: { ...entry.filter } })) } : {}),
  };
}

function latestEvent(profile: CoachProfile, key: string): CoachEvent | undefined {
  return profile.events.reduce<CoachEvent | undefined>(
    (latest, event) => event.key === key && (!latest || event.t >= latest.t) ? event : latest,
    undefined,
  );
}

function countsForFacet(profile: CoachProfile, facet: keyof CoachFacets, value: string): {
  useful: number;
  notUseful: number;
  n: number;
} {
  let useful = 0;
  let notUseful = 0;
  for (const event of profile.events) {
    if (event.verdict === "known" || event.facets[facet] !== value) continue;
    if (event.verdict === "useful") useful += 1;
    else notUseful += 1;
  }
  if (facet === "kind" && profile.prep_first && kindForPrep(profile.prep_first) === value) useful += 2;
  return { useful, notUseful, n: useful + notUseful };
}

function factorForFacet(profile: CoachProfile, facet: keyof CoachFacets, value: string): number {
  const counts = countsForFacet(profile, facet, value);
  return 1 + facetStrength[facet] * (counts.useful - counts.notUseful) / (counts.n + 2);
}

function copyProfile(profile: CoachProfile): CoachProfile {
  return validateProfile(profile);
}

function safeLocalStorage(): CoachStorageLike | null {
  try {
    return typeof globalThis.localStorage === "undefined" ? null : globalThis.localStorage;
  } catch {
    return null;
  }
}

export function cardKey(team: string, map: string, item: RecommendationItem): string {
  return `${team}|${map}|${item.kind ?? item.feature}|${item.title}`;
}

export function cardFacets(item: RecommendationItem, selectedMap: string): CoachFacets {
  const ability = item.ability;
  const scope = item.scope === "other_map" ? "other_map" : "on_map";
  const facets: CoachFacets = {
    kind: item.kind ?? item.feature,
    ability_class: abilityClass(ability),
    scope,
  };
  if (item.side) facets.side = item.side;
  if (item.window) facets.window = item.window;
  if (scope === "on_map") facets.map = selectedMap;
  return facets;
}

export function rateCard(
  profile: CoachProfile,
  key: string,
  facets: CoachFacets,
  verdict: CoachVerdict,
  t: number,
): CoachProfile {
  return {
    ...profile,
    events: [...profile.events, { key, verdict, facets: { ...facets }, t }],
  };
}

export function setPrepFirst(profile: CoachProfile, prepFirst: PrepFirst): CoachProfile {
  return { ...profile, prep_first: prepFirst };
}

export function togglePin(profile: CoachProfile, key: string): CoachProfile {
  if (profile.hidden?.includes(key)) return { ...profile, pins: profile.pins.filter((pin) => pin !== key) };
  const pins = profile.pins.includes(key)
    ? profile.pins.filter((pin) => pin !== key)
    : [...profile.pins, key];
  return { ...profile, pins };
}

export function toggleHidden(profile: CoachProfile, key: string): CoachProfile {
  const hidden = profile.hidden ?? [];
  return {
    ...profile,
    hidden: hidden.includes(key) ? hidden.filter((entry) => entry !== key) : [...hidden, key],
    pins: profile.pins.filter((pin) => pin !== key),
  };
}

export function setNote(profile: CoachProfile, key: string, note: string): CoachProfile {
  const notes = { ...profile.notes };
  if (note.trim()) notes[key] = note.trim();
  else delete notes[key];
  return { ...profile, notes };
}

export function coachWeight(profile: CoachProfile, facets: CoachFacets): number {
  let weight = 1;
  for (const facet of Object.keys(facetStrength) as (keyof CoachFacets)[]) {
    const value = facets[facet];
    if (typeof value === "string") weight *= factorForFacet(profile, facet, value);
  }
  return Math.max(0.5, Math.min(2, weight));
}

export function latestRating(profile: CoachProfile, key: string): CoachVerdict | null {
  return latestEvent(profile, key)?.verdict ?? null;
}

export function rankCards<T extends RecommendationItem>(
  items: T[],
  team: string,
  map: string,
  profile: CoachProfile,
): T[] {
  return items.map((item, index) => {
    const key = cardKey(team, map, item);
    const pinIndex = profile.pins.indexOf(key);
    const rating = latestRating(profile, key);
    const multiplier = rating === "useful" ? 1.2 : rating === "not_useful" ? 0.5 : rating === "known" ? 0.6 : 1;
    const score = (Number.isFinite(item.score) ? item.score : 0) * coachWeight(profile, cardFacets(item, map)) * multiplier;
    return { item, index, pinIndex, score };
  }).sort((left, right) => {
    if (left.pinIndex >= 0 || right.pinIndex >= 0) {
      if (left.pinIndex < 0) return 1;
      if (right.pinIndex < 0) return -1;
      if (left.pinIndex !== right.pinIndex) return left.pinIndex - right.pinIndex;
    }
    return right.score - left.score || left.index - right.index;
  }).map(({ item }) => item);
}

export function selectUseToday<T extends RecommendationItem>(
  items: T[],
  team: string,
  map: string,
  profile: CoachProfile,
  candidates: T[] = [],
): T[] {
  if (!profile.events.length && !profile.pins.length && !profile.prep_first && !profile.hidden?.length) return items;
  const selected: T[] = [];
  const seen = new Set<string>();
  let hasOtherMap = false;
  const pool = [...items, ...candidates].filter((card) => {
    const key = cardKey(team, map, card);
    if (card.use_today !== true || seen.has(key) || profile.hidden?.includes(key)) return false;
    seen.add(key);
    return true;
  });
  const ranked = rankCards(pool, team, map, profile);
  const selectionOrder = [...ranked];
  if (ranked.filter((item) => item.scope !== "other_map").length >= 3) selectionOrder.sort((a, b) => {
    const aPinned = profile.pins.includes(cardKey(team, map, a));
    const bPinned = profile.pins.includes(cardKey(team, map, b));
    if (aPinned !== bPinned) return aPinned ? -1 : 1;
    if (aPinned) return 0;
    return Number(a.scope === "other_map") - Number(b.scope === "other_map");
  });
  for (const item of selectionOrder) {
    if (item.scope === "other_map") {
      if (hasOtherMap) continue;
      hasOtherMap = true;
    }
    selected.push(item);
    if (selected.length === 3) break;
  }
  const player = selected[0]?.player;
  if (selected.length === 3 && player && selected.every((item) => item.player === player)
    && !profile.pins.includes(cardKey(team, map, selected[2]))) {
    const alternative = ranked.find((item) => !selected.includes(item)
      && (item.player !== player || (item.kind ?? item.feature) !== (selected[2].kind ?? selected[2].feature))
      && (item.scope !== "other_map" || !selected.slice(0, 2).some((card) => card.scope === "other_map")));
    if (alternative) {
      const score = (item: T): number => {
        const rating = latestRating(profile, cardKey(team, map, item));
        const multiplier = rating === "useful" ? 1.2 : rating === "not_useful" ? 0.5 : rating === "known" ? 0.6 : 1;
        return (Number.isFinite(item.score) ? item.score : 0) * coachWeight(profile, cardFacets(item, map)) * multiplier;
      };
      if (score(alternative) >= 0.75 * score(selected[2]) && score(alternative) <= 1.25 * score(selected[2])) selected[2] = alternative;
    }
  }
  return selected;
}

export function selectExportedUseToday<T extends RecommendationItem>(
  items: T[], team: string, map: string, profile: CoachProfile, candidates: T[] = [],
): T[] {
  // The export's measured attack and weak-spot fallbacks do not require a feature gate.
  const eligible = candidates.map((item) =>
    item.use_today !== true && item.validated !== false && item.layer &&
      ((item.feature === "a40" && item.kind === "attack_plan") || (item.feature === "f" && item.kind === "weak_spot"))
      ? { ...item, use_today: true }
      : item,
  );
  const selected = selectUseToday(items, team, map, profile, eligible);
  if (!profile.events.length && !profile.pins.length && !profile.prep_first && !profile.hidden?.length) return selected;
  return [...selected.filter((item) => item.layer), ...selected.filter((item) => !item.layer)];
}

export function positionReason(
  item: RecommendationItem,
  team: string,
  map: string,
  profile: CoachProfile,
  positionChanged: boolean,
  context?: { position: "new" | "up" | "down" | "top" | "steady" | "out"; profileMoved: boolean },
): string {
  if (context) {
    const prefix = { new: "New in Use today", up: "Up", down: "Down", top: "Top", steady: "In Use today", out: "" }[context.position];
    const label = prefix ? `${prefix} · ` : "";
    const key = cardKey(team, map, item);
    if (context.profileMoved && profile.pins.includes(key)) return `${label}you pinned this read`;
    const rating = latestRating(profile, key);
    if (context.profileMoved && rating) {
      const description = { useful: "you rated this read useful", not_useful: "you rated this read not useful", known: "you marked this read as known" }[rating];
      return `${label}${description}`;
    }
    if (context.profileMoved) {
      const facets = cardFacets(item, map);
      const influence = (Object.keys(facetStrength) as (keyof CoachFacets)[])
        .map((facet) => {
          const value = facets[facet];
          return typeof value === "string" ? { facet, value, change: Math.log(factorForFacet(profile, facet, value)) } : null;
        })
        .filter((entry): entry is NonNullable<typeof entry> => entry !== null && entry.change !== 0)
        .sort((a, b) => Math.abs(b.change) - Math.abs(a.change))[0];
      if (influence) {
        if ((context.position === "out" || context.position === "down") && influence.change > 0) return `${label}your profile weights other reads higher`;
        if ((context.position === "new" || context.position === "up") && influence.change < 0) return `${label}your profile weights other reads lower`;
        const direction = influence.change > 0 ? "up" : "down";
        const names: Record<keyof CoachFacets, string> = {
          kind: `${influence.value.replace(/_/g, " ")} reads`,
          ability_class: influence.value === "recon" ? "info reads" : influence.value === "trap" ? "traps" : `${influence.value} reads`,
          window: `${influence.value.replace("-", "–")} reads`,
          side: `${influence.value === "their_defence" ? "defence" : "attack"} reads`,
          scope: `${influence.value === "other_map" ? "other-map" : "on-map"} reads`,
          map: `${influence.value} reads`,
        };
        const matching = profile.events.filter((event) => !event.key.startsWith("preset:") && event.facets[influence.facet] === influence.value && event.verdict === (influence.change > 0 ? "useful" : "not_useful"));
        if (matching.length && !profile.prep_first && !profile.events.some((event) => event.key.startsWith("preset:"))) {
          return `${label}you rated ${matching.length} ${names[influence.facet]} ${influence.change > 0 ? "useful" : "not useful"}`;
        }
        const placed = context.position === "new" ? " placed" : "";
        return `${label}your profile weights${placed} ${names[influence.facet]} ${direction}`;
      }
      return `${label}your profile weights other reads higher`;
    }
    return `${label}strong score from this read's rate against the league`;
  }
  if (!positionChanged) return "";
  const key = cardKey(team, map, item);
  if (profile.pins.includes(key)) return "Pinned";
  if (latestRating(profile, key) === "known") return "You know this one";

  const facets = cardFacets(item, map);
  const influences = (Object.keys(facetStrength) as (keyof CoachFacets)[])
    .map((facet) => {
      const value = facets[facet];
      if (typeof value !== "string") return null;
      const counts = countsForFacet(profile, facet, value);
      const net = counts.useful - counts.notUseful;
      const logChange = Math.log(factorForFacet(profile, facet, value));
      return { facet, value, counts, net, logChange };
    })
    .filter((entry): entry is NonNullable<typeof entry> => entry !== null)
    .sort((left, right) => Math.abs(right.logChange) - Math.abs(left.logChange))[0];
  if (!influences || influences.net === 0) return "";
  const useful = influences.net > 0;
  const count = useful ? influences.counts.useful : influences.counts.notUseful;
  const names: Record<keyof CoachFacets, string> = {
    kind: `${influences.value.replace(/_/g, " ")} reads`,
    ability_class: `${influences.value} reads`,
    window: `${influences.value.replace("-", "–")} reads`,
    side: `${influences.value === "their_defence" ? "defence" : "attack"} reads`,
    scope: `${influences.value === "other_map" ? "other-map" : "on-map"} reads`,
    map: `${influences.value} reads`,
  };
  return useful
    ? `Up · you rated ${count} ${names[influences.facet]} useful`
    : `Down · ${count} ${names[influences.facet]} marked not useful`;
}

export function exportCoachProfile(profile: CoachProfile): string {
  return JSON.stringify(validateProfile(profile), null, 2);
}

export function parseCoachProfile(serialized: string): CoachProfile {
  let value: unknown;
  try {
    value = JSON.parse(serialized) as unknown;
  } catch {
    throw new TypeError("not a Tested Reads coach file");
  }
  return validateProfile(value);
}

export function createCoachStore(storage?: CoachStorageLike | null): CoachStore {
  let target = storage === undefined ? safeLocalStorage() : storage;
  let profile = emptyProfile();
  let dismissed = false;
  if (target) {
    try {
      const saved = target.getItem(COACH_STORAGE_KEY);
      if (saved) {
        try {
          profile = parseCoachProfile(saved);
        } catch {
          profile = emptyProfile();
        }
      }
      dismissed = target.getItem(QUESTION_STORAGE_KEY) === "done";
    } catch {
      target = null;
    }
  }
  const store: CoachStore = {
    get: () => copyProfile(profile),
    save: (nextProfile) => {
      profile = copyProfile(nextProfile);
      if (!target) return;
      try {
        target.setItem(COACH_STORAGE_KEY, exportCoachProfile(profile));
      } catch {
        target = null;
      }
    },
    isPersistent: () => target !== null,
    questionDone: () => profile.prep_first !== null || dismissed,
    dismissQuestion: () => {
      dismissed = true;
      if (!target) return;
      try {
        target.setItem(QUESTION_STORAGE_KEY, "done");
      } catch {
        target = null;
      }
    },
    reset: () => {
      profile = emptyProfile();
      dismissed = false;
      if (!target) return;
      try {
        target.removeItem(COACH_STORAGE_KEY);
        target.removeItem(QUESTION_STORAGE_KEY);
      } catch {
        target = null;
      }
    },
  };
  return store;
}