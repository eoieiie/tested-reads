import { expect, test } from "@playwright/test";

test("analysis views use borderless surfaces and a large headline result", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const surfaces = ".today-card, .panel, .tabs button, .topbar-actions button, select, details, .today-actions button, .roster-card, .roster-card button, .habit-row, .habit-switch button, .operator-summary section, .operator-summary button";
  for (const tab of ["", "players", "habits"]) {
    if (tab) await page.locator(`.tab-button[data-tab="${tab}"]`).click();
    const borders = await page.locator(surfaces).evaluateAll((nodes) => nodes.filter((node) => {
      const style = getComputedStyle(node);
      return node.getClientRects().length > 0 && node !== document.activeElement && [style.borderTopWidth, style.borderRightWidth, style.borderBottomWidth, style.borderLeftWidth].some((width) => parseFloat(width) > 0);
    }).map((node) => node.outerHTML.slice(0, 150)));
    expect(borders).toEqual([]);
  }
  await page.getByRole("button", { name: "About the numbers" }).click();
  const headline = page.locator("#about-dialog .headline-number").first();
  await expect(headline).toBeVisible();
  expect(parseFloat(await headline.evaluate((node) => getComputedStyle(node).fontSize))).toBeGreaterThanOrEqual(40);
});

test("data loading failure shows the logo and retry action", async ({ page }) => {
  await page.route("**/data-fake/index.json", (route) => route.abort());
  await page.goto("/?data=fake");
  await expect(page.locator(".error-state .app-logo")).toBeVisible();
  await expect(page.locator(".error-state").getByRole("button", { name: "Retry" })).toBeVisible();
});