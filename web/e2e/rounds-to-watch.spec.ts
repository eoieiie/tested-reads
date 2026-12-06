import { expect, test } from "@playwright/test";

test("Use today rounds open inline and stay visible at 1280x720", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/?data=fake");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();

  const firstCard = page.locator(".today-card").filter({ has: page.locator('[data-action="watch"]') }).first();
  await firstCard.getByRole("button", { name: "Rounds to watch" }).click();

  const panel = firstCard.locator(".watch-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("button", { name: "Close" })).toBeVisible();
  const rows = panel.locator("tbody tr");
  expect(await rows.count()).toBeGreaterThan(0);
  expect(await rows.count()).toBeLessThanOrEqual(12);
  const firstRow = rows.first();
  await expect(firstRow).toBeVisible();
  const bounds = await firstRow.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.y).toBeGreaterThanOrEqual(0);
  expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(720);
  const lastRowBounds = await rows.last().boundingBox();
  expect(lastRowBounds).not.toBeNull();
  expect(lastRowBounds!.y).toBeGreaterThanOrEqual(0);
  expect(lastRowBounds!.y + lastRowBounds!.height).toBeLessThanOrEqual(720);

  await panel.getByRole("button", { name: "Close" }).click();
  await expect(panel).toHaveCount(0);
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