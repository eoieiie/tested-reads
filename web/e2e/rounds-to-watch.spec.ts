import { expect, test } from "@playwright/test";

test("Use today rounds open inline and stay visible at 1280x720", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today.push({
      ...data.today[0],
      feature: "f",
      title: "Synthetic extra fake card",
    });
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();

  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(3);
  const otherCardHeights = await Promise.all([
    cards.nth(1).evaluate((card) => card.getBoundingClientRect().height),
    cards.nth(2).evaluate((card) => card.getBoundingClientRect().height),
  ]);
  const firstCard = cards.first();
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

test("sparse Use today data renders only existing cards and a zero-item message", async ({ page }) => {
  await page.goto("/?data=fake&team=fake-alpha");
  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(1);
  expect(await cards.count()).toBeLessThan(3);
  await expect(page.locator(".empty-card")).toHaveCount(0);
  await expect(page.locator(".today-card .feature-tag")).toHaveCount(await cards.count());

  await page.route("**/data-fake/teams/fake-alpha/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-alpha");
  await expect(page.locator(".today-card")).toHaveCount(0);
  await expect(page.getByText("No edge with enough evidence on this map yet. See the tabs below.", { exact: true })).toBeVisible();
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