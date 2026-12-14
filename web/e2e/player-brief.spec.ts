import { expect, test } from "@playwright/test";

test("player cards show the selected-map plan, sampled status and habit date", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/brief-test.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/brief-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [
      { player: "Fake One", agents: ["Skye", "Fade"], last_match: "2025-08-30", defence_samples: { fakemapa: 16 },
        lanes: { fakemapa: { site: "A", n: 10, share: 0.6 } }, habits: [
          { key: "fake", map: "fakemapa", agent: "breach", zone: "A Main", label: "Strong", k: 7, n: 10,
            league_rate: null, by_event: [], series: [{ date: "2025-04-12T00:00:00Z", event: "Fake Event", k: 7, n: 10 }] },
        ] },
      { player: "Fake Two", agents: [], last_match: "2025-04-12", defence_samples: { fakemapa: 16 }, lanes: {}, habits: [] },
    ],
  } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [{ feature: "c", title: "Fake A setup", spot: "A Main", side: "their_defence", k: 7, n: 10,
      score: 3, plan: "Clear A Main.", watch: [
        { opponent: "Fake Rival", event: "Fake Event", map_number: 2, round_number: 4 },
        { opponent: "Fake Rival", event: "Fake Event", map_number: 2, round_number: 8 },
        { opponent: "Fake Rival", event: "Fake Event", map_number: 2, round_number: 6 },
      ] }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&tab=players");
  const cards = page.locator(".roster-card");
  await expect(cards.first().locator(".player-brief-line")).toHaveText([
    "Your lane · A · 6/10 attack rounds", "Their risk · Fake A setup · A Main · 7/10", "Today · Clear A Main.",
    "Rounds · vs Fake Rival · Fake Event · Map 2 · Rounds 4, 8 and 6",
  ]);
  await expect(cards.nth(1).locator(".player-status")).toHaveText(["No repeated defence habit on Fakemapa in 16 sampled rounds", "No attack-lane sample on Fakemapa."]);
  await expect(cards.nth(1).getByRole("button", { name: "Habits", exact: true })).toHaveCount(0);
  await cards.first().getByRole("button", { name: "Habits", exact: true }).click();
  await expect(cards.first().getByRole("button", { name: "All maps" })).toHaveCount(0);
  await expect(cards.first().locator(".player-habit h4")).toContainText("on Breach");
  await expect(cards.first().getByLabel("Goal start")).toHaveValue("2025-08-31");
  await expect(cards.first()).toContainText("Data through 2025-04-12");
});

test("brief shows three numbered cast-from markers matching its list", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [1, 2, 3].map((number) => ({
      feature: "c", title: `Fake setup ${number}`, spot: "A Main", side: "their_defence", k: 7, n: 10, score: 4 - number,
      plan: "Clear the setup.", watch: [1, 2, 3].map((round_number) => ({ opponent: "Fake Rival", event: "Fake Event", map_number: 2, round_number })),
      layer: { grid: 64, cells: [], site: null, spot: { name: "A Main", u: number / 5, v: number / 5 } },
    }));
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&view=brief");
  await expect(page.getByRole("heading", { name: "Use today on the map" })).toBeVisible();
  await expect(page.locator("#brief-map")).toHaveAttribute("data-markers", "1,2,3");
  await expect(page.locator(".brief-card-number")).toHaveText(["1.", "2.", "3."]);
  await expect(page.locator(".brief-card h3")).toHaveText(["Fake setup 1", "Fake setup 2", "Fake setup 3"]);
  await expect(page.locator(".brief-evidence").first()).toContainText("vs Fake Rival · Fake Event · Map 2 · Rounds 1, 2 and 3");
  await expect(page.locator(".brief-legend")).toContainText("1-3: cast from, numbered as in the list");
});