import { describe, expect, it } from "vitest";
import type { RecommendationItem } from "./data";
import {
  COACH_STORAGE_KEY,
  cardFacets,
  cardKey,
  coachWeight,
  createCoachStore,
  exportCoachProfile,
  latestRating,
  parseCoachProfile,
  positionReason,
  rankCards,
  rateCard,
  selectExportedUseToday,
  selectUseToday,
  setNote,
  setPrepFirst,
  togglePin,
  toggleHidden,
  type CoachFacets,
  type CoachProfile,
  type CoachStorageLike,
} from "./coach";
import { COACH_PRESETS } from "./coachPresets";

const facets: CoachFacets = {
  kind: "utility",
  ability_class: "recon",
  side: "their_defence",
  window: "0-20",
  scope: "on_map",
  map: "fakemapa",
};

const emptyProfile = (): CoachProfile => ({
  version: 1,
  prep_first: null,
  events: [],
  pins: [],
  hidden: [],
  notes: {},
  goals: [],
});

const item = (title: string, score: number, options: Partial<RecommendationItem> = {}): RecommendationItem => ({
  feature: "c",
  kind: "utility",
  title,
  line: title,
  use_today: true,
  k: 8,
  n: 10,
  rate: 0.8,
  league_k: 2,
  league_n: 10,
  league_rate: 0.2,
  score,
  watch: [],
  ...options,
});

class MemoryStorage implements CoachStorageLike {
  values = new Map<string, string>();

  getItem(key: string): string | null {
    return this.values.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    this.values.set(key, value);
  }

  removeItem(key: string): void {
    this.values.delete(key);
  }
}

describe("coach profile", () => {
  it("exports, imports and resets saved situations and validates their filters", () => {
    const saved = { name: "Defence · Full buy", filter: { buy: "full" as const, score: "any" as const, side: "defence" as const, round: "any" as const, ults: "any" as const } };
    const profile = { ...emptyProfile(), situations: [saved] };
    expect(parseCoachProfile(exportCoachProfile(profile)).situations).toEqual([saved]);
    const store = createCoachStore(new MemoryStorage());
    store.save(profile);
    expect(store.get().situations).toEqual([saved]);
    store.reset();
    expect(store.get().situations ?? []).toEqual([]);
    expect(() => parseCoachProfile(JSON.stringify({ ...profile, situations: Array(9).fill(saved) }))).toThrow();
    expect(() => parseCoachProfile(JSON.stringify({ ...profile, situations: [{ ...saved, filter: { ...saved.filter, buy: "invalid" } }] }))).toThrow();
  });
  it("hides and unpins reads, replaces them, and preserves them across profile storage", () => {
    const cards = [item("One", 4), item("Two", 3), item("Three", 2), item("Four", 1)];
    const key = cardKey("Fake Team", "fakemapa", cards[0]);
    const profile = toggleHidden(togglePin(emptyProfile(), key), key);
    expect(profile.pins).toEqual([]);
    expect(profile.hidden).toEqual([key]);
    expect(togglePin(profile, key).pins).toEqual([]);
    expect(parseCoachProfile(JSON.stringify({ ...profile, pins: [key] })).pins).toEqual([]);
    expect(selectUseToday(cards.slice(0, 3), "Fake Team", "fakemapa", profile, cards.slice(3)).map((card) => card.title)).toEqual(["Two", "Three", "Four"]);
    expect(parseCoachProfile(exportCoachProfile(profile)).hidden).toEqual([key]);
    const storage = new MemoryStorage();
    createCoachStore(storage).save(profile);
    const store = createCoachStore(storage);
    expect(store.get().hidden).toEqual([key]);
    store.reset();
    expect(store.get().hidden).toEqual([]);
    expect(toggleHidden(profile, key).hidden).toEqual([]);
    const { hidden: _hidden, ...oldProfile } = emptyProfile();
    expect(parseCoachProfile(JSON.stringify(oldProfile)).hidden).toEqual([]);
    expect(() => parseCoachProfile(JSON.stringify({ ...emptyProfile(), hidden: [4] }))).toThrow();
  });
  it("diversifies a one-player top three at the weighted score threshold without displacing pins", () => {
    const same = [item("One", 10, { player: "A" }), item("Two", 9, { player: "A" }), item("Three", 8, { player: "A" })];
    const other = item("Other", 6, { player: "B" });
    const profile = rateCard(emptyProfile(), "unrelated", facets, "known", 1);
    expect(selectUseToday(same, "Fake Team", "fakemapa", profile, [other]).map((card) => card.title))
      .toEqual(["One", "Two", "Other"]);
    expect(selectUseToday(same, "Fake Team", "fakemapa", profile, [{ ...other, score: 5.99 }]).map((card) => card.title))
      .toEqual(["One", "Two", "Three"]);
    expect(selectUseToday(same, "Fake Team", "fakemapa", profile, [{ ...other, score: 10.01, scope: "other_map" }]).map((card) => card.title))
      .toEqual(["One", "Two", "Three"]);
    const type = item("Different type", 6, { player: "A", kind: "pistol_utility" });
    expect(selectUseToday(same, "Fake Team", "fakemapa", profile, [type]).map((card) => card.title))
      .toEqual(["One", "Two", "Different type"]);
    const pinned = { ...profile, pins: same.map((card) => cardKey("Fake Team", "fakemapa", card)) };
    expect(selectUseToday(same, "Fake Team", "fakemapa", pinned, [other])).toEqual(same);
    const rated = rateCard(profile, cardKey("Fake Team", "fakemapa", other), cardFacets(other, "fakemapa"), "not_useful", 2);
    expect(selectUseToday(same, "Fake Team", "fakemapa", rated, [other]).map((card) => card.title))
      .toEqual(["One", "Two", "Three"]);
  });

  it("includes exported standout candidates while retaining explicit exclusions", () => {
    const first = item("First", 3);
    const second = item("Second", 2);
    const third = item("Third", 1);
    const extra = item("Extra", 2.5, { feature: "f", kind: "weak_spot", use_today: false, layer: { grid: 1, cells: [], spot: null, site: null } });
    const excluded = item("Excluded", 10, { use_today: false, layer: extra.layer });
    const today = [first, second, third];
    expect(selectExportedUseToday(today, "Fake Team", "fakemapa", emptyProfile(), [extra, excluded])).toEqual(today);
    const selected = selectExportedUseToday(today, "Fake Team", "fakemapa", COACH_PRESETS[1].profile, [extra, excluded]);
    expect(selected).toContainEqual({ ...extra, use_today: true });
    expect(selected[0]).toEqual({ ...extra, use_today: true });
    expect(selected.some((card) => card.title === "Excluded")).toBe(false);
  });

  it("builds card keys and the selected-map facets", () => {
    const card = item("Fake recon read", 1, { ability: "recon-bolt", window: "0-20", side: "their_defence" });
    expect(cardKey("Fake Team", "fakemapa", card)).toBe("Fake Team|fakemapa|utility|Fake recon read");
    expect(cardFacets(card, "fakemapa")).toEqual(facets);
    expect(cardFacets(item("Other map read", 1, { scope: "other_map", map: "Sunset" }), "fakemapa")).toEqual({
      kind: "utility",
      ability_class: "other",
      scope: "other_map",
    });
  });

  it("combines facet weights, applies prep-first ratings, and clamps the result", () => {
    const utility = COACH_PRESETS[0].profile;
    expect(coachWeight(emptyProfile(), facets)).toBe(1);
    expect(coachWeight(utility, facets)).toBeGreaterThan(1);
    expect(coachWeight(COACH_PRESETS[1].profile, { ...facets, kind: "habit" })).toBeGreaterThan(1);

    const manyUseful = Array.from({ length: 500 }, (_value, index) => ({
      key: `useful-${index}`,
      verdict: "useful" as const,
      facets,
      t: index,
    }));
    const manyNotUseful = manyUseful.map((event) => ({ ...event, verdict: "not_useful" as const }));
    expect(coachWeight({ ...emptyProfile(), events: manyUseful }, facets)).toBe(2);
    expect(coachWeight({ ...emptyProfile(), events: manyNotUseful }, facets)).toBe(0.5);
  });

  it("does not let known ratings change facet weights and explains changed positions", () => {
    const read = item("Recon read", 1, { ability: "owl-drone", side: "their_defence" });
    const key = cardKey("Fake Team", "fakemapa", read);
    const knownProfile = rateCard(emptyProfile(), key, facets, "known", 1);
    expect(coachWeight(knownProfile, facets)).toBe(1);
    expect(latestRating(knownProfile, key)).toBe("known");
    expect(positionReason(read, "Fake Team", "fakemapa", knownProfile, true)).toBe("You know this one");
    expect(positionReason(read, "Fake Team", "fakemapa", knownProfile, false)).toBe("");

    const usefulProfile = {
      ...emptyProfile(),
      events: [
        rateCard(emptyProfile(), "one", { ...facets, kind: "weak_spot" }, "useful", 1).events[0],
        rateCard(emptyProfile(), "two", { ...facets, kind: "habit" }, "useful", 2).events[0],
        rateCard(emptyProfile(), "three", facets, "useful", 3).events[0],
      ],
    };
    expect(positionReason(read, "Fake Team", "fakemapa", usefulProfile, true)).toBe("Up · you rated 3 recon reads useful");
    expect(positionReason(read, "Fake Team", "fakemapa", rateCard(emptyProfile(), key, facets, "not_useful", 1), true))
      .toContain("Down · 1");
  });

  it("distinguishes score, direct rating, pins and profile weights in today reasons", () => {
    const trap = item("Trap", 2, { ability: "turret" });
    const team = "Fake Team";
    const map = "fakemapa";
    const trapProfile = COACH_PRESETS[3].profile;
    expect(positionReason(trap, team, map, trapProfile, true, { position: "new", profileMoved: true }))
      .toBe("New in Use today · your profile weights placed traps up");
    expect(positionReason(trap, team, map, trapProfile, false, { position: "top", profileMoved: false }))
      .toBe("Top · strong score from this read's rate against the league");
    expect(positionReason(trap, team, map, togglePin(trapProfile, cardKey(team, map, trap)), true, { position: "up", profileMoved: true }))
      .toBe("Up · you pinned this read");
    const rated = rateCard(emptyProfile(), cardKey(team, map, trap), cardFacets(trap, map), "useful", 1);
    expect(positionReason(trap, team, map, rated, true, { position: "up", profileMoved: true }))
      .toBe("Up · you rated this read useful");
    const recon = item("Recon", 1, { ability: "recon-bolt" });
    expect(positionReason(recon, team, map, trapProfile, true, { position: "out", profileMoved: true }))
      .toBe("your profile weights info reads down");
    expect(positionReason(trap, team, map, setPrepFirst(emptyProfile(), "utility"), true, { position: "up", profileMoved: true }))
      .toBe("Up · your profile weights utility reads up");
    const ratings = ["recon-bolt", "turret", "zero-point"].reduce((profile, ability, index) => {
      const read = item(`Rated ${index}`, 1, { ability });
      return rateCard(profile, cardKey(team, map, read), cardFacets(read, map), "useful", index);
    }, emptyProfile());
    expect(positionReason(trap, team, map, ratings, true, { position: "up", profileMoved: true }))
      .toBe("Up · you rated 3 utility reads useful");
    expect(positionReason(trap, team, map, ratings, true, { position: "out", profileMoved: true }))
      .toBe("your profile weights other reads higher");
  });

  it("supports immutable ratings, prep preferences, pins, and notes", () => {
    const original = emptyProfile();
    const rated = rateCard(original, "card", facets, "useful", 1);
    expect(original.events).toHaveLength(0);
    expect(rated.events).toHaveLength(1);
    expect(setPrepFirst(rated, "operator").prep_first).toBe("operator");
    expect(togglePin(rated, "card").pins).toEqual(["card"]);
    expect(togglePin(togglePin(rated, "card"), "card").pins).toEqual([]);
    expect(setNote(rated, "card", "  review this  ").notes.card).toBe("review this");
    expect(setNote(setNote(rated, "card", "review"), "card", " ").notes).toEqual({});
  });

  it("ranks pinned cards in pin order and stable scores for validated Use today only", () => {
    const first = item("First", 1);
    const second = item("Second", 3);
    const invalid = item("Not in today", 99, { use_today: false, validated: true });
    const profile = { ...emptyProfile(), pins: [cardKey("Fake Team", "fakemapa", first)] };
    expect(rankCards([first, second], "Fake Team", "fakemapa", profile).map((card) => card.title))
      .toEqual(["First", "Second"]);
    expect(selectUseToday([first, second, invalid], "Fake Team", "fakemapa", profile).map((card) => card.title))
      .toEqual(["First", "Second"]);
    expect(selectUseToday([invalid], "Fake Team", "fakemapa", profile)).toEqual([]);

    const equal = [item("Earlier", 1), item("Later", 1)];
    expect(rankCards(equal, "Fake Team", "fakemapa", emptyProfile()).map((card) => card.title))
      .toEqual(["Earlier", "Later"]);
  });

  it("keeps at most one other-map card while selecting three cards", () => {
    const profile = setPrepFirst(emptyProfile(), "utility");
    const onMapOne = item("On map 1", 4);
    const otherOne = item("Other map 1", 3, { scope: "other_map" });
    const otherTwo = item("Other map 2", 2, { scope: "other_map" });
    const onMapTwo = item("On map 2", 1);
    expect(selectUseToday([onMapOne, otherOne, otherTwo, onMapTwo], "Fake Team", "fakemapa", profile)
      .map((card) => card.title)).toEqual(["On map 1", "Other map 1", "On map 2"]);
  });

  it("preserves the export until a rating, pin, or prep preference expands the validated pool", () => {
    const first = item("First", 1);
    const second = item("Second", 3);
    const third = item("Third", 2);
    const outsider = item("Outside today", 2.5, { ability: "recon-bolt" });
    const invalid = item("Unvalidated", 100, { use_today: false, validated: false });
    const today = [first, second, third];
    const candidates = [outsider, outsider, invalid];
    expect(selectUseToday(today, "Fake Team", "fakemapa", emptyProfile(), candidates)).toEqual(today);
    expect(selectUseToday(today, "Fake Team", "fakemapa", { ...emptyProfile(), notes: { note: "hello" } }, candidates)).toEqual(today);
    const profile = rateCard(emptyProfile(), cardKey("Fake Team", "fakemapa", outsider), cardFacets(outsider, "fakemapa"), "useful", 1);
    const selected = selectUseToday(today, "Fake Team", "fakemapa", profile, candidates);
    expect(selected).toContain(outsider);
    expect(selected).not.toContain(invalid);
    expect(selected.filter((card) => card.title === outsider.title)).toHaveLength(1);
    expect(selectUseToday(today, "Fake Team", "fakemapa", togglePin(emptyProfile(), cardKey("Fake Team", "fakemapa", outsider)), candidates)[0]).toBe(outsider);
    expect(selectUseToday(today, "Fake Team", "fakemapa", setPrepFirst(emptyProfile(), "utility"), candidates)).not.toEqual(today);
  });

  it("exports and validates versioned profiles and round-trips ranking", () => {
    const cards = [item("A", 3), item("B", 2), item("C", 1)];
    const before = rateCard(emptyProfile(), cardKey("Fake Team", "fakemapa", cards[2]), facets, "useful", 1);
    const serialized = exportCoachProfile(before);
    const imported = parseCoachProfile(serialized);
    expect(imported.version).toBe(1);
    expect(rankCards(cards, "Fake Team", "fakemapa", imported).map((card) => card.title))
      .toEqual(rankCards(cards, "Fake Team", "fakemapa", before).map((card) => card.title));
    expect(() => parseCoachProfile("{")).toThrow("not a Tested Reads coach file");
    expect(() => parseCoachProfile(JSON.stringify({ ...before, version: 2 }))).toThrow("not a Tested Reads coach file");
    expect(() => parseCoachProfile(JSON.stringify({ ...before, pins: [4] }))).toThrow("not a Tested Reads coach file");
  });

  it("round-trips goals and accepts older profiles without goals", () => {
    const goal = { player: "Player01", habit_key: "fake|habit", target_date: "2026-01-02", created_at: "2026-01-01T12:00:00.000Z" };
    const profile = { ...emptyProfile(), goals: [goal] };
    const store = createCoachStore(new MemoryStorage());
    store.save(profile);
    expect(parseCoachProfile(exportCoachProfile(store.get()))).toEqual(profile);
    const { goals: _goals, ...oldProfile } = profile;
    expect(parseCoachProfile(JSON.stringify(oldProfile)).goals).toEqual([]);
    expect(() => parseCoachProfile(JSON.stringify({ ...profile, goals: [{ ...goal, target_date: 1 }] }))).toThrow();
    store.reset();
    expect(store.get().goals).toEqual([]);
  });

  it("stores under the versioned key and falls back to memory when storage is unavailable", () => {
    const storage = new MemoryStorage();
    const store = createCoachStore(storage);
    const profile = rateCard(emptyProfile(), "card", facets, "useful", 10);
    store.save(profile);
    expect(COACH_STORAGE_KEY).toBe("tested-reads:coach");
    expect(JSON.parse(storage.getItem(COACH_STORAGE_KEY) ?? "{}").version).toBe(1);
    expect(createCoachStore(storage).get()).toEqual(profile);
    store.dismissQuestion();
    expect(store.questionDone()).toBe(true);
    store.reset();
    expect(store.get()).toEqual(emptyProfile());
    expect(store.questionDone()).toBe(false);

    const memoryStore = createCoachStore(null);
    memoryStore.save(profile);
    expect(memoryStore.get()).toEqual(profile);
    expect(memoryStore.isPersistent()).toBe(false);
  });

  it("rejects corrupted stored JSON without losing the usable profile wrapper", () => {
    const storage = new MemoryStorage();
    storage.setItem(COACH_STORAGE_KEY, "{bad json");
    expect(createCoachStore(storage).get()).toEqual(emptyProfile());
  });
});