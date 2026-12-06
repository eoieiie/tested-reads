import { expect, test } from "@playwright/test";

test("Use today rounds open inline and stay visible at 1280x720", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const sample = {
      feature: "a40",
      title: "Synthetic fake scouting card",
      headline: "Synthetic A Main setup",
      stat: "2/3 · league 1/3",
      line: "Synthetic aggregate detail",
      detail: "Fake-only detail for the browser test.",
      side: "their_defence",
      plan: "Fake-only suggestion.",
      use_today: true,
      matches_seen: 2,
      matches_total: 3,
      passes: true,
      validated: true,
      k: 2,
      n: 3,
      rate: 2 / 3,
      league_k: 1,
      league_n: 3,
      league_rate: 1 / 3,
      score: 1,
      watch: [{ event: "VCT Fake Event", date: "2026-01-01", map_number: 2, round_number: 14, t: 0, note: "Synthetic fake round" }],
      layer: {
        name: "Synthetic A Main layer",
        grid: 64,
        cells: [[1, 2, 1], [3, 4, 2], [5, 6, 3], [7, 8, 4], [9, 10, 5]],
        spot: { u: 0.3, v: 0.35, name: "Synthetic A Main spot" },
        site: "A",
      },
      site: "A",
    };
    data.team = "2GAME eSports";
    data.today = [
      { ...sample, feature: "f", title: "Synthetic fake weak spot", headline: "Their defence after losing the first duel", line: "2GAME eSports won 13/26 rounds.", detail: "2GAME eSports won 13/26 rounds.", side: "their_defence", layer: null },
      sample,
      { ...sample, feature: "c", title: "Synthetic fake utility", headline: "Synthetic B Main utility", layer: { ...sample.layer, spot: { u: 0.7, v: 0.65, name: "Synthetic B Main spot" }, site: "B" }, site: "B" },
    ];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();

  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(3);
  await expect(page.locator(".legend-title")).toHaveText("Synthetic A Main layer");
  await expect(page.locator(".legend-label")).toHaveText("rounds");
  const todayText = await page.locator(".today-section").innerText();
  expect(todayText).not.toMatch(/(?<![A-Za-z0-9_])\d{4,}(?![A-Za-z0-9_])/);
  for (const card of await cards.all()) await expect(card).not.toContainText("league 0%");
  await expect(page.locator('.today-card[data-feature="habit"]')).toHaveCount(0);
  const otherCardHeights = await Promise.all([
    cards.nth(1).evaluate((card) => card.getBoundingClientRect().height),
    cards.nth(2).evaluate((card) => card.getBoundingClientRect().height),
  ]);
  const firstCard = cards.first();
  await firstCard.click();
  await expect(page.locator(".legend-title")).toHaveText("Synthetic A Main layer");
  await expect(firstCard).toHaveClass(/selected/);
  await firstCard.getByRole("button", { name: "Rounds to watch" }).click();

  const panel = page.locator(".today-section > .watch-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("button", { name: "Close" })).toBeVisible();
  const rows = panel.locator(".watch-row");
  expect(await rows.count()).toBeGreaterThan(0);
  expect(await rows.count()).toBeLessThanOrEqual(12);
  const firstRow = rows.first();
  await expect(firstRow).toBeVisible();
  await expect(firstRow.locator(".watch-row-main")).toContainText(/Map\s+\d+\s+·\s+Round\s+\d+\s+·\s+0:\d{2}/);
  await expect(firstRow.locator(".watch-row-meta")).toContainText(/VCT Fake Event · 2026-01-01/);
  const bounds = await firstRow.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.y).toBeGreaterThanOrEqual(0);
  expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(720);
  await expect(firstRow).toBeInViewport();
  expect(await cards.nth(1).evaluate((card) => card.getBoundingClientRect().height)).toBe(otherCardHeights[0]);
  expect(await cards.nth(2).evaluate((card) => card.getBoundingClientRect().height)).toBe(otherCardHeights[1]);

  await panel.getByRole("button", { name: "Close" }).click();
  await expect(panel).toHaveCount(0);
});

test("map falls back to the first layered active-tab item when Use today has no layers", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const layeredItem = {
      feature: "a40", title: "Synthetic tab layer", headline: "Synthetic tab layer", line: "Fake aggregate",
      detail: "Fake aggregate", stat: "2/3", side: "their_defence", plan: "Fake suggestion", use_today: false,
      matches_seen: 2, matches_total: 3, passes: true, validated: true, k: 2, n: 3, rate: 2 / 3,
      league_k: 1, league_n: 3, league_rate: 1 / 3, score: 1, watch: [],
      layer: { name: "Synthetic tab layer", grid: 64, cells: [[1, 2, 1]], spot: null, site: null },
    };
    data.today = [{ ...layeredItem, feature: "f", title: "Synthetic weak spot", headline: "Their defence weak spot", layer: null }];
    data.attack_plan = [layeredItem];
    await route.fulfill({ response, json: data });
  });

  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.locator(".legend-title")).toHaveText("Synthetic tab layer");
  await expect(page.locator(".today-card")).toHaveClass(/selected/);
  await page.locator(".today-card").click();
  await expect(page.locator(".today-card")).toHaveClass(/selected/);
  await expect(page.locator(".legend-title")).toHaveText("Synthetic tab layer");
});

test("Use today is hidden when a fake team-map has no items", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  let empty = false;
  await page.route("**/data-fake/teams/fake-alpha/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = empty ? [] : [{
      feature: "a40", title: "Synthetic fake item", headline: "Synthetic fake item", line: "Fake aggregate",
      stat: "1/2", side: "their_defence", plan: "Fake suggestion", use_today: true, matches_seen: 1,
      matches_total: 2, k: 1, n: 2, rate: 0.5, league_k: 1, league_n: 3, league_rate: 1 / 3,
      score: 1, watch: [],
    }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-alpha");
  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(1);
  await expect(page.locator("#today-title")).toHaveText("Use today");

  empty = true;
  await page.goto("/?data=fake&team=fake-alpha");
  await expect(page.locator(".today-card")).toHaveCount(0);
  await expect(page.locator(".today-section")).toHaveCount(0);
  await expect(page.getByText("No edge with enough evidence on this map yet.")).toHaveCount(0);
});

test("About the numbers uses English measurement names and not-built labels", async ({ page }) => {
  await page.goto("/?data=fake&team=fake-alpha");
  await page.getByRole("button", { name: "About the numbers" }).click();

  const dialog = page.locator("#about-dialog");
  const measurements = dialog.locator(".validation-table").first();
  await expect(measurements).toContainText("First-duel location");
  await expect(measurements).toContainText("Next-round buy");
  await expect(measurements).toContainText("Retake timing");
  await expect(measurements).not.toContainText("Other candidate");
  await expect(measurements).not.toContainText("first_duel_spot");
  await expect(dialog).toContainText("these passed: VCT: Attack plan (0:20, descriptive), Attack plan (0:40)");
  await expect(dialog).not.toContainText("a20");
  await expect(dialog).not.toContainText("a40");
  await expect(dialog.locator(".not-built").first()).toHaveText(
    "Not built: First-duel location, Next-round buy, Retake timing.",
  );
});

test("map legend names all player positions when no item is selected", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [];
    data.attack_plan = [];
    data.utility = [];
    data.weak_spots = [];
    data.habits = [];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.locator(".legend-title")).toHaveText("All player positions");
});

test("Attack plan does not repeat the primary passing item in its list", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const sample = {
      feature: "a40", title: "Synthetic top", headline: "Synthetic top passing item", line: "Fake aggregate",
      stat: "4/6 · league 2/6", side: "their_defence", plan: "Fake suggestion", use_today: false,
      matches_seen: 4, matches_total: 6, passes: true, validated: true, k: 4, n: 6, rate: 2 / 3,
      league_k: 2, league_n: 6, league_rate: 1 / 3, score: 1, watch: [],
    };
    data.attack_plan = [sample, { ...sample, title: "Synthetic second", headline: "Synthetic second passing item", stat: "3/5 · league 2/5" }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=attack_plan");

  await expect(page.locator(".conclusion-primary")).toContainText("Synthetic top passing item");
  await expect(page.locator(".conclusion-primary")).toContainText("4/6 · league 2/6");
  await expect(page.locator(".recommendation-list .recommendation-row")).toHaveCount(1);
  await expect(page.locator(".recommendation-list")).toContainText("Synthetic second passing item");
  await expect(page.locator(".recommendation-list")).not.toContainText("Synthetic top passing item");
});

test("Operator view shows holders, timed layers, and its descriptive note", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await page.getByRole("button", { name: "Operator", exact: true }).click();

  await expect(page.locator(".operator-summary .method-note")).toContainText("Descriptive, not a prediction");
  await expect(page.getByRole("button", { name: "Show 0–20 s holder layer" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show 20–40 s holder layer" })).toBeVisible();
  await expect(page.locator(".operator-window-grid section h4")).toHaveText(["0–20 s", "20–40 s"]);
  await expect(page.locator(".operator-summary")).toContainText(/Not their usual holder \d+\/\d+/);
  await expect(page.locator(".operator-summary")).toContainText(/Different holder from their previous Operator round \d+\/\d+/);
});

test("the 1280px scouting layout has no horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await page.getByRole("button", { name: "Operator", exact: true }).click();
  const widths = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
  }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.body).toBeLessThanOrEqual(widths.viewport);
});

test("player cards mirror the habit player's agent and k/n", async ({ page }) => {
  await page.goto("/?data=fake&tab=habits");
  const rows = page.locator(".habit-row");
  await expect(rows.first()).toBeVisible();
  const cards = page.locator(".player-card:not(.muted)");
  await expect(cards).toHaveCount(await rows.count());

  for (let index = 0; index < await rows.count(); index += 1) {
    const row = rows.nth(index);
    const card = cards.nth(index);
    const player = await row.locator(".habit-select strong").textContent();
    const details = await row.locator(".habit-select span").textContent();
    const cardDetails = await card.locator(":scope > span").first().textContent();
    const rowKn = await row.locator(":scope > span").first().textContent();
    const cardMetrics = await card.locator(":scope > span").nth(1).textContent();

    expect(await card.locator("strong").textContent()).toBe(player);
    expect(cardDetails).toBe(details?.replace(/^\(([^)]*)\)/, "$1"));
    expect(cardMetrics?.split(" · ")[0]).toBe(rowKn?.trim());
  }
});