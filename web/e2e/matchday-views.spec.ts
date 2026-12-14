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

test("the first screen fits a narrow viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?team=flyquest-red&map=haven");
  await expect(page.locator(".today-card").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("secondary small text meets contrast on the lightest dark surface", async ({ page }) => {
  await page.goto("/?view=brief");
  const color = await page.locator(".brief-evidence").first().evaluate((node) => getComputedStyle(node).color);
  const values = color.match(/[\d.]+/g)!.map(Number);
  const background = [33, 33, 37];
  const luminances = [background, background.map((channel, index) => channel * (1 - values[3]) + values[index] * values[3])].map((rgb) => {
    const linear = rgb.map((channel) => channel / 255).map((channel) => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  });
  expect((luminances[1] + 0.05) / (luminances[0] + 0.05)).toBeGreaterThanOrEqual(4.5);
});

for (const viewport of [{ width: 1440, height: 900 }, { width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test(`views fit and text is not clipped at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/?team=flyquest-red&map=haven");
    await expect(page.locator(".today-card").first()).toBeVisible();
    const tabs = await page.locator(".tab-button").count();
    for (let index = 0; index <= tabs; index += 1) {
      if (index < tabs) await page.locator(".tab-button").nth(index).click();
      else await page.goto("/?team=flyquest-red&map=haven&view=brief");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
      const clipped = await page.locator(".today-line, .recommendation-plan, .player-brief-line, .brief-card h3, .brief-card p, .brief-notice, .brief-legend").evaluateAll((nodes) => nodes.filter((node) => {
        const style = getComputedStyle(node);
        return node.getClientRects().length > 0 && ((style.overflowX !== "visible" && node.scrollWidth > node.clientWidth + 1) || (style.overflowY !== "visible" && node.scrollHeight > node.clientHeight + 1));
      }).map((node) => node.className));
      expect(clipped).toEqual([]);
      const faintMeta = await page.locator("body *").evaluateAll((nodes) => nodes.filter((node) => {
        const style = getComputedStyle(node);
        return !node.closest(".visually-hidden") && node.getClientRects().length > 0 && node.childNodes.length > 0 && [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim()) && parseFloat(style.fontSize) < 14 && style.color === "rgba(244, 244, 246, 0.4)";
      }).map((node) => `${node.tagName}.${node.className} in ${node.parentElement?.className}`));
      expect(faintMeta).toEqual([]);
    }
  });
}