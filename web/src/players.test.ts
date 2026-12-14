import { describe, expect, it } from "vitest";
import type { RecommendationItem, RosterPlayer, TeamMapData } from "./data";
import { formatHabitLine, habitDataThrough, playerBrief, playerRisk, playerStatus, nextGoalDate, playerLines, playerMap, spotSite, visibleHabits } from "./players";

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
  it("selects the same measured risk as the brief, only for a matching lane and map", () => {
    const risk = item("A Main", 5);
    expect(playerRisk(player, "haven", opponent("haven", [risk]))).toBe(risk);
    expect(playerRisk(player, "haven", opponent("abyss", [risk]))).toBeUndefined();
    expect(playerRisk(player, "missing", opponent("haven", [risk]))).toBeUndefined();
    expect(playerRisk(player, "haven", opponent("haven", [item("B Main", 9)]))).toBeUndefined();
  });
  it("builds ordered selected-map lane, matched risk, plan and evidence lines", () => {
    const risk = item("A Main", 5, { title: "Fake A setup", plan: "Expect a setup. Watch the entry. Clear A Main.", watch: [
      { opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 2, round_number: 4 },
      { opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 2, round_number: 8 },
      { opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 2, round_number: 6 },
    ] });
    expect(playerBrief(player, "haven", opponent("haven", [item("B Main", 100)], [risk]))).toEqual([
      { label: "Your lane", text: "A · 6/10 attack rounds" },
      { label: "Their risk", text: "Fake A setup · A Main · 7/10" },
      { label: "Today", text: "Expect a setup. Watch the entry. Clear A Main." },
      { label: "Rounds", text: "vs Fake Rival · Fake Event · Map 2 · Rounds 4 and 8" },
    ]);
    expect(playerBrief(player, "haven", opponent("haven", [item("A Main", 1, { plan: "Single action." })]))[2].text).toBe("Single action.");
    expect(playerBrief(player, "missing", opponent("haven", [risk]))).toEqual([]);
    expect(playerBrief(player, "haven", opponent("haven", [item("A Main", 1)]))[1].text).toBe("A Main · 7/10");
    expect(playerBrief(player, "haven", opponent("haven", [], []))).toEqual([{ label: "Your lane", text: "A · 6/10 attack rounds" }]);
    expect(playerBrief({ ...player, lanes: { haven: { site: "A", n: 100, share: 0.29 } } }, "haven")).toEqual([]);
    expect(playerBrief({ ...player, lanes: { haven: { site: "A", n: 100, share: 0.3 } } }, "haven")[0].text).toBe("Most used lane · 30% · A · 30/100 attack rounds");
    expect(playerBrief({ ...player, lanes: { haven: { site: "A", n: 100, share: 0.5 } } }, "haven")[0].text).toBe("A · 50/100 attack rounds");
  });

  it("explains missing selected-map lane and risk independently of habits", () => {
    expect(playerStatus(player, "lotus", [])).toBe("");
    expect(playerStatus({ ...player, lanes: { haven: { site: "A", n: 0, share: 0 } } }, "haven", [])).toBe("");
    expect(playerStatus({ ...player, lanes: { haven: { site: "A", n: 10, share: 0.29 } } }, "haven", [])).toBe("Lane varies on Haven: each lane appears in less than 30% of attack rounds.");
    expect(playerStatus(player, "haven", playerBrief(player, "haven"))).toBe("");
    expect(playerStatus(player, "haven", playerBrief(player, "haven", opponent("haven", [item("A Main", 1)])))).toBe("");
  });

  it("defaults goals to the next UTC calendar day, including year boundaries", () => {
    expect(nextGoalDate("2025-04-12")).toBe("2025-04-13");
    expect(nextGoalDate("2024-12-31")).toBe("2025-01-01");
    expect(nextGoalDate(null)).toBe("");
    const habit = { ...player.habits[0], series: [
      { date: "2025-04-12T00:00:00Z", event: "Fake", k: 3, n: 4 },
      { date: "2025-01-01T00:00:00Z", event: "Fake", k: 4, n: 6 },
    ] };
    expect(habitDataThrough(habit, "2025-08-30")).toBe("2025-04-12");
    expect(habitDataThrough(player.habits[0], "2025-08-30")).toBe("2025-08-30");
  });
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
    expect(lines[1]).toMatchObject({ site: "A", spot: "A Site", k: 8, n: 12, map: "haven" });
    expect(playerLines({ ...player, lanes: { haven: { site: "A", n: 10, share: 0.29 } } }, "haven", { haven: data }).some((line) => line.kind === "operator")).toBe(false);
    expect(playerLines(player, "haven", { haven: { ...data, operator: { ...data.operator!, position_windows: { t10: { n: 12, spots: { "A Site": 7 } } } } } }).some((line) => line.kind === "operator")).toBe(false);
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