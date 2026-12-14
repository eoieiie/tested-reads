import { expect, test } from "@playwright/test";

test("three compact cards show their evidence and fit on screen", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = ["Garage", "Site", "Mid"].map((spot, index) => ({
      feature: "c", kind: "utility", title: `${spot} utility`, headline: `Cast from ${spot} · Turret`,
      line: "Fake aggregate read", plan: `Clear ${spot} utility before committing to the site.`,
      use_today: true, k: 8, n: 10, rate: 0.8, league_k: 2, league_n: 10, league_rate: 0.2,
      score: 3 - index, watch: [
        { opponent: "Fake opponent", event: "Fake event", date: "2026-01-01", map_number: 1, round_number: 4 },
        { opponent: "Fake older", event: "Fake event", date: "2025-01-01", map_number: 2, round_number: 8 },
      ],
      layer: { grid: 1, cells: [], spot: null, site: null },
    }));
    data.utility = data.today;
    data.weak_spots = [{ ...data.today[0], feature: "f", kind: "weak_spot", title: "Fake weak spot", headline: "Fake weak spot" }];
    data.attack_plan = [];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  const cards = page.locator(".today-section .today-card");
  await expect(cards).toHaveCount(3);
  await expect(cards.first().locator(".recommendation-plan")).toHaveText("Clear Garage utility before committing to the site.");
  await expect(cards.first().locator(".today-line")).toHaveText("Garage · Turret, early setup");
  await expect(cards.first().locator(".today-seen")).toHaveText("Seen: vs Fake opponent · Fake event · Map 1 · Round 4");
  await expect(cards.first().locator(".on-map-tag")).toBeVisible();
  expect(await cards.first().evaluate((card) => {
    const plan = card.querySelector(".recommendation-plan")!;
    const title = card.querySelector(".today-title-row")!;
    const seen = card.querySelector(".today-seen")!;
    const watch = card.querySelector('[data-action="watch"]')!;
    return [plan, title, seen].every((element, index, list) =>
      Boolean(element.compareDocumentPosition([...list.slice(1), watch][index]) & Node.DOCUMENT_POSITION_FOLLOWING));
  })).toBe(true);
  const boxes = await cards.evaluateAll((elements) => elements.map((element) => {
    const box = element.getBoundingClientRect();
    return { height: box.height, bottom: box.bottom };
  }));
  console.log("Card measurements (1280x800):", JSON.stringify(boxes));
  expect(boxes.every((box) => box.bottom <= 800)).toBe(true);
  await cards.first().getByRole("button", { name: "Rounds to watch" }).click();
  await expect(page.locator(".today-section > .watch-panel .watch-row")).toHaveCount(2);
  await page.locator('.tab-button[data-tab="weak_spots"]').click();
  const weak = page.locator('.tab-content .today-card').filter({ hasText: "Fake weak spot" });
  await expect(weak.locator(".recommendation-plan")).toHaveText("Clear Garage utility before committing to the site.");
  await expect(weak.locator(".today-seen")).toHaveText("Seen: vs Fake opponent · Fake event · Map 1 · Round 4");
  await weak.getByRole("button", { name: /^Rate/ }).click();
  await weak.getByRole("button", { name: "Pin to brief" }).click();
  await expect(weak.locator(".coach-mark")).toHaveAttribute("aria-label", "Pinned");
  await weak.getByRole("button", { name: "Note", exact: true }).click();
  await weak.getByRole("textbox").fill("Fake coach note");
  await weak.getByRole("textbox").blur();
  await expect(weak.locator(".coach-note")).toHaveText("Fake coach note");
  await weak.getByRole("button", { name: /^Rate/ }).click();
  await expect(weak.getByRole("button", { name: /^Rate/ })).toHaveAttribute("aria-expanded", "false");
  await expect(weak.getByRole("button", { name: "Pin to brief", includeHidden: true })).toBeHidden();
});

test("on-map cards fill the row at desktop widths and stack on mobile", async ({ page }) => {
  let count = 2;
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [1, 2, 3].slice(0, count).map((number) => ({
      feature: "c", title: `Fake ${number}`, spot: `Spot ${number}`, score: 4 - number,
      k: 7, n: 10, plan: "Clear the setup.", watch: [1, 2, 3].map((round_number) => ({
        opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 1, round_number,
      })),
    }));
    await route.fulfill({ response, json: data });
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  for (const expected of [2, 3]) {
    count = expected;
    if (expected === 3) await page.reload();
    const grid = page.locator(".on-map-grid");
    const cards = grid.locator(".today-card");
    await expect(cards).toHaveCount(expected);
    const dimensions = await cards.evaluateAll((elements) => elements.map((el) => ({ x: el.getBoundingClientRect().x, y: el.getBoundingClientRect().y, width: el.getBoundingClientRect().width, right: el.getBoundingClientRect().right })));
    expect(new Set(dimensions.map((box) => box.y)).size).toBe(1);
    expect(Math.abs(dimensions[0].width - dimensions.at(-1)!.width)).toBeLessThan(1);
    expect(Math.abs((await grid.boundingBox())!.x + (await grid.boundingBox())!.width - dimensions.at(-1)!.right)).toBeLessThan(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1280);
  }
  await page.locator(".on-map-grid .today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
  await expect(page.locator(".today-section > .watch-panel .watch-row")).toHaveCount(3);
  await page.setViewportSize({ width: 390, height: 900 });
  const y = await page.locator(".on-map-grid .today-card").evaluateAll((elements) => elements.map((el) => el.getBoundingClientRect().y));
  expect(new Set(y).size).toBe(3);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});