import { afterEach, describe, expect, it, vi } from "vitest";
import { loadIndex, loadMap, loadRoster, loadTeamMap } from "./data";

afterEach(() => vi.unstubAllGlobals());

describe("aggregate data loaders", () => {
  it("loads the fake index from the selected data root", async () => {
    const payload = { groups: { vct: [], gc: [] } };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => payload });
    vi.stubGlobal("fetch", fetchMock);

    await expect(loadIndex("data-fake")).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith("./data-fake/index.json");
  });

  it("loads a team-map aggregate by team and map slug", async () => {
    const payload = { today: [], attack_plan: [] };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => payload });
    vi.stubGlobal("fetch", fetchMock);

    await expect(loadTeamMap("data", "cloud9", "abyss")).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith("./data/teams/cloud9/abyss.json");
  });

  it("drops a group without a measured card test", async () => {
    const payload = { public_card_test: { vct: { cards: 3 }, gc: {} } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => payload }));

    const index = await loadIndex("data-fake");
    expect(index.public_card_test).toEqual({ vct: { cards: 3 } });
  });

  it("treats an empty operator object as no Operator data", async () => {
    const payload = { team: "Fake Opponent GC", map: "fakemapa", operator: {} };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => payload }));

    const data = await loadTeamMap("data-fake", "fake-opponent-gc", "fakemapa");
    expect(data.operator).toBeUndefined();
  });

  it("loads map density and marker aggregates", async () => {
    const payload = { cells: [[1, 2, 3]], sites: [], zones: [], callouts: [] };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => payload });
    vi.stubGlobal("fetch", fetchMock);

    await expect(loadMap("data-fake", "fakemapa")).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith("./data-fake/maps/fakemapa.json");
  });

  it("loads a roster under the selected data root", async () => {
    const payload = { group: "vct", team: "Cloud9", roster: [] };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => payload });
    vi.stubGlobal("fetch", fetchMock);
    await expect(loadRoster("data-fake", "data/players/vct.json")).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith("./data-fake/players/vct.json");
  });

  it("reports non-successful aggregate requests", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 404 }));

    await expect(loadIndex("data")).rejects.toThrow("Request failed (404)");
  });
});