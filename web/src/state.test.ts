import { describe, expect, it } from "vitest";
import type { IndexData } from "./data";
import { openingMap, parseUrlState, serializeUrlState } from "./state";

const index: IndexData = {
  generated_at: "2026-01-01T00:00:00Z",
  coverage: {
    vct: { events: [], series: 0, rounds: 0, first_match_date: null, last_match_date: null },
    gc: { events: [], series: 0, rounds: 0, first_match_date: null, last_match_date: null },
  },
  headline: {
    vct: { model_rate: null, league_rate: null, difference: null, difference_interval: [null, null], n: 0 },
    gc: { model_rate: null, league_rate: null, difference: null, difference_interval: [null, null], n: 0 },
  },
  team_specific_headline: { vct: false, gc: false },
  team_specific_other_history_mean_rate: { vct: null, gc: null },
  method: "Synthetic method line.",
  groups: {
    vct: [{ team: "Alpha", slug: "alpha", maps: [{ map: "abyss", def_rounds: 20 }] }],
    gc: [{ team: "Bravo GC", slug: "bravo-gc", maps: [{ map: "haven", def_rounds: 12 }] }],
  },
  default: { team: "bravo-gc", map: "haven" },
};

describe("URL state", () => {
  it("defaults to the 0–20 s time window when no time is present", () => {
    expect(parseUrlState("", index)).toMatchObject({ team: "bravo-gc", map: "haven", t: "0-20", notice: "" });
  });

  it("parses valid team, map, time, tab, and item values", () => {
    expect(parseUrlState("?team=bravo-gc&map=haven&t=0-20&tab=utility&item=turret", index)).toEqual({
      team: "bravo-gc",
      map: "haven",
      t: "0-20",
      tab: "utility",
      view: "utility",
      item: "turret",
      notice: "",
    });
  });

  it("falls invalid values back to the default team, map, time, and tab with a notice", () => {
    const state = parseUrlState("?team=missing&map=unknown&t=bad&tab=unknown", index);
    expect(state).toEqual({
      team: "bravo-gc",
      map: "haven",
      t: "20-40",
      tab: "attack_plan",
      view: "attack",
      item: "",
      notice: "Invalid team; showing the default team. Invalid map; showing the default map for this team. Invalid time window; showing 20–40 s. Invalid tab; showing Attack plan.",
    });
  });

  it("falls back to the first map for the selected team", () => {
    expect(parseUrlState("?team=bravo-gc&map=abyss", index)).toMatchObject({
      team: "bravo-gc",
      map: "haven",
      notice: "Invalid map; showing the default map for this team.",
    });
  });

  it("accepts and serializes the players tab", () => {
    const state = parseUrlState("?tab=players", index);
    expect(state.tab).toBe("players");
    expect(serializeUrlState(state, "")).toContain("tab=players");
  });

  it("maps legacy tabs and honors explicit page views", () => {
    expect(parseUrlState("?tab=weak_spots", index).view).toBe("habits");
    expect(parseUrlState("?tab=players&view=operator", index).view).toBe("operator");
    expect(serializeUrlState(parseUrlState("?view=pool", index), "")).toContain("view=pool");
    expect(serializeUrlState(parseUrlState("?view=brief", index), "")).toContain("view=brief");
    expect(parseUrlState("?tab=attack_plan", index).view).toBe("attack");
    expect(parseUrlState("?tab=utility", index).view).toBe("utility");
    expect(parseUrlState("?view=attack&tab=utility", index).view).toBe("attack");
    expect(serializeUrlState(parseUrlState("?view=utility", index), "")).toContain("view=utility");
  });

  it("serializes UI state while preserving the fake-data selector", () => {
    expect(serializeUrlState({
      team: "alpha",
      map: "abyss",
      t: "0-20",
      tab: "weak_spots",
      item: "weak|title",
      notice: "",
    }, "?data=fake&unused=yes")).toBe("?data=fake&unused=yes&team=alpha&map=abyss&t=0-20&tab=weak_spots&item=weak%7Ctitle");
  });

  it("removes a cleared item selection from the URL", () => {
    expect(serializeUrlState({
      team: "alpha",
      map: "abyss",
      t: "20-40",
      tab: "attack_plan",
      item: "",
      notice: "",
    }, "?item=old")).not.toContain("item=");
  });

  it("round trips situation filters without affecting legacy links", () => {
    const state = parseUrlState("?view=situations&sit=attack,gun,full,behind,2%2B", index);
    expect(state.sit).toEqual({ side: "attack", round: "gun", buy: "full", score: "behind", ults: "2+" });
    expect(parseUrlState(serializeUrlState(state, ""), index).sit).toEqual(state.sit);
    expect(parseUrlState("?tab=utility", index).sit).toBeUndefined();
  });

  it("opens a team on its default or first map, or on its most played map when the first has one half of defence or less", () => {
    const teams = {
      ...index,
      groups: {
        vct: [{ team: "Alpha", slug: "alpha", maps: [{ map: "abyss", def_rounds: 9 }, { map: "lotus", def_rounds: 71 }, { map: "split", def_rounds: 71 }] }],
        gc: [
          { team: "Bravo GC", slug: "bravo-gc", maps: [{ map: "abyss", def_rounds: 50 }, { map: "haven", def_rounds: 12 }] },
          { team: "Delta GC", slug: "delta-gc", maps: [{ map: "ascent", def_rounds: 13 }, { map: "lotus", def_rounds: 71 }] },
        ],
      },
    };
    expect(openingMap(teams, teams.groups.vct[0])).toBe("lotus");
    expect(openingMap(teams, teams.groups.gc[0])).toBe("haven");
    expect(openingMap(teams, teams.groups.gc[1])).toBe("ascent");
    expect(openingMap(teams, undefined)).toBe("");
    expect(parseUrlState("?team=alpha", teams)).toMatchObject({ team: "alpha", map: "lotus", notice: "" });
    expect(parseUrlState("?team=alpha&map=abyss", teams)).toMatchObject({ map: "abyss" });
  });
});
