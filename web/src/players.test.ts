import { describe, expect, it } from "vitest";
import type { RecommendationItem, RosterPlayer, TeamMapData } from "./data";
import { formatHabitLine, playerLines, playerMap, spotSite, visibleHabits } from "./players";

const player: RosterPlayer = {
  player: "Fake Player", agents: ["Sova"],
  lanes: { haven: { site: "A", share: 0.6, n: 10 }, abyss: { site: "B", share: 0.7, n: 20 } },
  habits: [
    { key: "a", map: "haven", agent: "Sova", zone: "A", label: "Strong", k: 7, n: 10, league_rate: 0.4, by_event: [], series: [] },
    { key: "b", map: "abyss", agent: "Sova", zone: "B", label: "Lean", k: 8, n: 20, league_rate: null, by_event: [], series: [] },
  ],
};

const item = (spot: string, score: number, extra: Partial<RecommendationItem> = {}): RecommendationItem => ({
  feature: "c", title: spot, line: spot, spot, agent: "sova", ability: "recon-bolt", score, k: 7, n: 10, rate: 0.7,
  league_k: 2, league_n: 10, league_rate: 0.2, use_today: true, watch: [], side: "their_defence", ...extra,
});

const opponent = (map: string, utility: RecommendationItem[], today: RecommendationItem[] = []): TeamMapData => ({
  team: "Fake Team", map, group: "vct", def_rounds: 20, utility, today,
  attack_plan: [], weak_spots: [], habits: [], players: [],
  operator: { defence_rounds: { operator_k: 15, operator_n: 20 }, holders: [], forward: {}, main_holder: null, others_k: 0, note: "",
    position_windows: { t10: { n: 12, spots: { "A Main": 3, "A Site": 5, "B Main": 9 } } } },
});

describe("player cards", () => {
  it("never summarizes a habit from another map or below the detail threshold", () => {
    const other = { ...player.habits[1], k: 19 };
    const short = { ...player.habits[0], n: 7, k: 7 };
    expect(playerLines({ ...player, habits: [other, short] }, "haven", {}).filter((line) => line.kind === "habit")).toEqual([]);
    expect(playerLines({ ...player, habits: [other, player.habits[0]] }, "haven", {})).toMatchObject([{ kind: "habit", habit: { key: "a" } }]);
    expect(visibleHabits(player, "HAVEN").map((habit) => habit.key)).toEqual(["a"]);
    expect(visibleHabits(player, "haven", true).map((habit) => habit.key)).toEqual(["a", "b"]);
  });
  it("describes timing and status habits with their side, zone, counts and only a different map", () => {
    for (const label of ["Strong", "Lean", "Changes often", ""]) {
      expect(formatHabitLine({ ...player.habits[0], label }, "haven")).toBe("Holds A on defence · 7/10 defence rounds with a position sample");
      expect(formatHabitLine({ ...player.habits[0], label }, "abyss")).toBe("Holds A on defence · 7/10 defence rounds with a position sample · Haven");
    }
    expect(formatHabitLine({ ...player.habits[0], label: "Defence at 0:15" }, "haven"))
      .toBe("Defence at A 15 s after barriers drop · 7/10 defence rounds with a position sample");
    expect(formatHabitLine({ ...player.habits[0], label: "Defence at 0:30" }, "abyss"))
      .toBe("Defence at A 30 s after barriers drop · 7/10 defence rounds with a position sample · Haven");
    expect(formatHabitLine({ ...player.habits[0], map: undefined, label: "Strong" }, "haven"))
      .toBe("Holds A on defence · 7/10 defence rounds with a position sample");
  });
  it("prefers the selected map and falls back by coverage", () => {
    expect(playerMap(player, "haven")).toBe("haven");
    expect(playerMap(player, "missing")).toBe("abyss");
    expect(playerMap({ ...player, lanes: {}, habits: [] }, "missing")).toBeNull();
  });

  it("recognizes site callouts without treating unrelated words as sites", () => {
    expect(["A Main", "B Site", "C Long", "Mid (A–B)", "Market", "Back Site"].map(spotSite))
      .toEqual(["A", "B", "C", "Mid", null, null]);
  });

  it("selects the best matching defence item, Operator spot and highest-rate habit on the selected map", () => {
    const data = opponent("haven", [item("A Main", 2), item("B Site", 99)], [
      item("A Site", 4), item("A Lobby", 50, { side: "their_attack" }),
      item("A Window", 100, { scope: "other_map", map: "abyss" }),
    ]);
    const lines = playerLines(player, "haven", { haven: data });
    expect(lines.map((line) => line.kind)).toEqual(["utility", "operator", "habit"]);
    expect(lines[0]).toMatchObject({ item: { spot: "A Site" }, map: "haven" });
    expect(lines[1]).toMatchObject({ spot: "A Site", k: 5, n: 12, map: "haven" });
    expect(lines[2]).toMatchObject({ habit: { key: "a" } });
    expect(playerLines({ ...player, habits: [...player.habits, { ...player.habits[1], key: "high", k: 18 }] }, "haven", { haven: data })[2])
      .toMatchObject({ habit: { key: "a" } });
  });

  it("uses fallback opponent data and drops missing, unsupported or mismatched sources", () => {
    const data = opponent("abyss", [item("B Main", 3)]);
    expect(playerLines(player, "missing", { abyss: data })).toMatchObject([
      { kind: "utility", map: "abyss", item: { spot: "B Main" } },
      { kind: "operator", map: "abyss", spot: "B Main", k: 9 },
    ]);
    expect(playerLines(player, "haven", {})).toMatchObject([{ kind: "habit", habit: { key: "a" } }]);
    expect(playerLines({ ...player, lanes: {}, habits: [{ ...player.habits[0], n: 0 }] }, "haven", { haven: data })).toEqual([]);
    expect(playerLines({ ...player, habits: [{ ...player.habits[0], n: 7 }] }, "haven", { haven: opponent("haven", [item("B Main", 3)]) }).map((line) => line.kind)).toEqual(["operator"]);
  });

  it("requires a defence utility source with a measured agent, ability and spot", () => {
    const data = opponent("haven", [
      item("A Main", 1), item("A Site", 10, { side: undefined }),
      item("A Site", 20, { agent: undefined }), item("A Site", 30, { ability: undefined }),
      item("", 40, { site: "A" }),
    ]);
    expect(playerLines(player, "haven", { haven: data })[0]).toMatchObject({ item: { spot: "A Main" } });
  });
});