import { expect, test } from "@playwright/test";

test("player cards use the group roster, fall back by map and print one card", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/vct.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/vct.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [
      { player: "Fake One", agents: ["Sova"], lanes: { fakemapa: { site: "A", share: 0.6, n: 10 } }, habits: [
        { key: "one", map: "fakemapa", agent: "Sova", zone: "A Main", label: "Strong", league_rate: 0.3, k: 7, n: 10, by_event: [], series: [] },
      ] },
      { player: "Fake Two", agents: ["Jett"], lanes: { other: { site: "B", share: 0.75, n: 20 } }, habits: [
        { key: "two", map: "other", agent: "Jett", zone: "B Main", label: "Lean", league_rate: null, k: 8, n: 20, by_event: [], series: [] },
      ] },
    ],
  } }));
  const recommendation = (spot: string, score: number) => ({
    feature: "c", kind: "utility", title: `Clear ${spot}`, line: `Clear ${spot}`, spot, agent: "sova", ability: "recon-bolt", side: "their_defence",
    score, k: 6, n: 10, rate: 0.6, league_k: 2, league_n: 10, league_rate: 0.2, use_today: true, watch: [], plan: `Sova casts Recon Bolt from ${spot}: hold your first peek.`,
  });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.utility = [recommendation("A Main", 2), recommendation("B Main", 99)];
    data.today = [recommendation("A Site", 4)];
    data.operator.position_windows.t10 = { n: 10, spots: { "A Main": 3, "A Site": 5, "B Main": 8 } };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/teams/fake-bravo/other.json", (route) => route.fulfill({ json: {
    team: "Fake Bravo", map: "other", group: "vct", def_rounds: 20,
    utility: [recommendation("B Window", 3)], today: [],
    operator: { position_windows: { t10: { n: 10, spots: { "B Main": 4, "A Site": 9 } } } },
  } }));
  await page.addInitScript(() => {
    window.print = () => {
      const visible = [...document.querySelectorAll<HTMLElement>(".roster-card")]
        .filter((card) => getComputedStyle(card).display !== "none");
      document.body.dataset.printed = visible.map((card) => card.querySelector("h3")?.textContent).join(",");
      document.body.dataset.printHeader = getComputedStyle(document.querySelector<HTMLElement>(".topbar")!).display;
      document.body.dataset.printHabit = visible[0]?.querySelector(".player-habit h4")?.textContent ?? "";
    };
  });
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  await expect(page.locator('.tab-button[data-tab="players"]')).toBeVisible();
  await expect(page.locator('.tab-button[data-tab="players"]')).not.toHaveClass(/active/);
  await page.getByRole("navigation", { name: "Analysis tabs" }).getByRole("button", { name: "Players", exact: true }).click();
  const cards = page.locator(".roster-card");
  await expect(cards).toHaveCount(2);
  await expect(cards.first().locator(".roster-meta")).toHaveText("Cloud9 · Sova · Fakemapa");
  await expect(cards.first()).toContainText("Lane · Attack at A 30 s after barriers drop · 60% of entries (10 attack rounds with a position sample)");
  await expect(cards.first()).toContainText("Sova Recon Bolt cast from A Site · 6 of 10 defence rounds where the player used it before or within 20 s after barriers drop");
  await expect(cards.first()).toContainText("Sova casts Recon Bolt from A Site: hold your first peek.");
  await expect(page.locator(".shared-operator")).toContainText("Operator at A Site · 5 of 10 Operator defence rounds where the holder was alive at 10 or 15 s after barriers drop");
  await expect(cards.first()).not.toContainText("B Main");
  await expect(cards.first()).toContainText("Your habit · Holds A Main on defence · 7/10 defence rounds with a position sample");
  await expect(cards.nth(1)).toContainText("Other · other map");
  await expect(cards.nth(1)).toContainText("Sova Recon Bolt cast from B Window · 6 of 10 defence rounds where the player used it before or within 20 s after barriers drop · Other");
  await expect(cards.nth(1)).toContainText("Sova casts Recon Bolt from B Window: hold your first peek.");
  await expect(page.locator(".shared-operator")).toContainText("Operator at B Main · 4 of 10 Operator defence rounds where the holder was alive at 10 or 15 s after barriers drop · Other");
  await expect(cards.nth(1)).not.toContainText("Your habit · Holds B Main");
  await expect(cards.nth(1)).not.toContainText("league");
  await cards.nth(1).getByRole("button", { name: "Habits", exact: true }).click();
  await expect(cards.nth(1).locator(".player-habit")).toHaveCount(0);
  await cards.nth(1).getByRole("button", { name: "All maps" }).click();
  await expect(cards.nth(1).locator(".player-habit h4")).toHaveText("Jett · Holds B Main on defence · 8/20 defence rounds with a position sample · Other");
  await page.setViewportSize({ width: 1280, height: 720 });
  const widths = await page.evaluate(() => ({ viewport: window.innerWidth, document: document.documentElement.scrollWidth, body: document.body.scrollWidth }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.body).toBeLessThanOrEqual(widths.viewport);
  await page.emulateMedia({ media: "print" });
  await cards.nth(1).getByRole("button", { name: "Print player" }).click();
  await expect(page.locator("body")).toHaveAttribute("data-printed", "Fake Two");
  await expect(page.locator("body")).toHaveAttribute("data-print-header", "none");
  await expect(page.locator("body")).toHaveAttribute("data-print-habit", "Jett · Holds B Main on defence · 8/20 defence rounds with a position sample · Other");
  await page.emulateMedia({ media: "screen" });
  await expect(cards).toHaveCount(2);
});

test("shared Operator lines appear once while each player's lane has utility", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/shared-test.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/shared-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: ["Fake One", "Fake Two"].map((player) => ({
      player, agents: [], lanes: { fakemapa: { site: "A", share: 0.6, n: 10 } }, habits: [],
    })),
  } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.utility = [{ feature: "c", kind: "utility", title: "Fake utility", spot: "A Main", agent: "sova", ability: "recon-bolt", side: "their_defence", score: 2, k: 6, n: 10 }];
    data.today = [];
    data.operator.position_windows.t10 = { n: 10, spots: { "A Main": 5 } };
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  const cards = page.locator(".roster-card");
  await expect(page.locator(".shared-operator")).toContainText("Operator at A Main");
  await expect(cards).toHaveCount(2);
  for (const card of await cards.all()) {
    await expect(card).not.toContainText("Their Operator");
    await expect(card).not.toContainText("Operator at A Main");
    await expect(card).toContainText("Their utility");
    await expect(card).toContainText("A Main");
  }
});

test("the default team and map show readable measured player lines", async ({ page }) => {
  await page.goto("/");
  await page.locator('.tab-button[data-tab="players"]').click();
  const cards = page.locator(".roster-card");
  await expect(cards.first()).toBeVisible();
  for (const label of ["Their utility", "Your habit"]) {
    expect(await cards.locator("p > strong", { hasText: label }).count()).toBeGreaterThan(0);
  }
  await expect(page.locator(".shared-operator")).toHaveCount(1);
  await expect(cards.locator("p > strong", { hasText: "Their Operator" })).toHaveCount(0);
  const habitLines = cards.locator("p").filter({ has: page.locator("strong", { hasText: "Your habit" }) });
  for (const line of await habitLines.all()) {
    await expect(line).toContainText(/(?:defence|Defence).*\d+\/\d+/);
    await expect(line).not.toContainText(/Your habit\s*·\s*(?:Strong|Lean|Changes often)\s*·/);
  }
  for (const card of await cards.all()) {
    const summary = card.locator("p").filter({ has: page.locator("strong", { hasText: "Your habit" }) });
    const text = (await summary.count()) ? (await summary.innerText()).replace(/^Your habit\s*·\s*/, "") : "";
    await card.getByRole("button", { name: "Habits", exact: true }).click();
    if (text) await expect(card.locator(".player-habit h4").filter({ hasText: text })).toHaveCount(1);
  }
});

test("lane labels reflect the entry share boundaries", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/lane-test.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/lane-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [0.29, 0.3, 0.49, 0.5].map((share) => ({
      player: `Fake ${share}`, agents: [], lanes: { fakemapa: { site: "A", share, n: 100 } }, habits: [],
    })),
  } }));
  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  const cards = page.locator(".roster-card");
  await expect(cards).toHaveCount(4);
  await expect(cards.nth(0)).not.toContainText("lane");
  for (const [index, percent] of [[1, 30], [2, 49]]) {
    await expect(cards.nth(index).locator(".changes-often")).toContainText(`Most used lane · Attack at A 30 s after barriers drop · ${percent}% of entries`);
  }
  await expect(cards.nth(3)).toContainText("Lane · Attack at A 30 s after barriers drop · 50% of entries");
  await expect(cards.nth(3).locator(".changes-often")).toHaveCount(0);
});

test("Players is hidden for each Cloud9 roster team", async ({ page }) => {
  for (const team of ["cloud9", "cloud9-gc"]) {
    await page.goto(`/?data=fake&team=${team}&tab=players`);
    await expect(page.locator(".workspace")).toBeVisible();
    await expect(page.locator('.tab-button[data-tab="players"]')).toHaveCount(0);
  }
});

test("Players is hidden for self-scout and when the roster is unavailable", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/vct.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/vct.json", (route) => route.fulfill({ json: { group: "vct", team: "Cloud9", roster: [{ player: "Fake", agents: [], lanes: {}, habits: [] }] } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.self_scout = true;
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  await expect(page.locator(".workspace")).toBeVisible();
  await expect(page.locator('.tab-button[data-tab="players"]')).toHaveCount(0);
  await page.unroute("**/data-fake/players/vct.json");
  await page.route("**/data-fake/players/vct.json", (route) => route.fulfill({ status: 404 }));
  await page.unroute("**/data-fake/teams/fake-bravo/fakemapa.json");
  await page.reload();
  await expect(page.locator(".workspace")).toBeVisible();
  await expect(page.locator('.tab-button[data-tab="players"]')).toHaveCount(0);
});