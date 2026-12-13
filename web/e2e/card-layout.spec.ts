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