import { expect, test } from "@playwright/test";

test.use({ deviceScaleFactor: 2 });

/**
 * The map redraws one frame after its area changes size. A font that arrives late changes that area,
 * so measuring right after the fonts are ready can catch the map before it is redrawn.
 */
const fillsItsArea = (element: HTMLCanvasElement): boolean => {
  const bounds = element.parentElement!.getBoundingClientRect();
  return Math.abs(parseFloat(element.style.width) - bounds.width) < 1
    && Math.abs(parseFloat(element.style.height) - bounds.height) < 1
    && element.width === Math.round(parseFloat(element.style.width) * devicePixelRatio)
    && element.height === Math.round(parseFloat(element.style.height) * devicePixelRatio);
};

for (const viewport of [{ width: 1280, height: 800 }, { width: 1440, height: 900 }]) {
  for (const [name, url, selector] of [
    ["Lotus", "/?team=swimtrek-blue&map=lotus", ".map-panel canvas"],
    ["default", "/", ".map-panel canvas"],
    ["brief", "/?view=brief&team=flyquest-red&map=haven", "#brief-map"],
    ["players", "/?team=flyquest-red&map=haven&tab=players", ".map-panel canvas"],
    ["opponent habits", "/?team=flyquest-red&map=haven&tab=habits", ".map-panel canvas"],
  ]) {
    test(`${name} map and page stay stable at ${viewport.width}px on Retina`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto(url);
      const canvas = page.locator(selector);
      await expect(canvas).toBeVisible();
      const skip = page.locator('[data-action="coach-skip"]');
      if (await skip.isVisible()) await skip.click();
      if (name === "players" || name === "opponent habits") {
        await expect(page.locator(`[data-action="view"][data-view="${name === "players" ? "players" : "habits"}"]`)).toHaveAttribute("aria-current", "page");
      }
      await page.evaluate(() => document.fonts.ready);
      await expect.poll(() => canvas.evaluate(fillsItsArea)).toBe(true);
      const before = await canvas.evaluate((element) => ({
        canvas: element.getBoundingClientRect().height,
        page: document.documentElement.scrollHeight,
      }));
      await page.waitForTimeout(1500);
      const after = await canvas.evaluate((element) => ({
        canvas: element.getBoundingClientRect().height,
        page: document.documentElement.scrollHeight,
      }));
      expect(after).toEqual(before);
    });
  }
}

for (const [url, selector] of [
  ["/?team=swimtrek-blue&map=lotus", ".map-panel canvas"],
  ["/?view=brief&team=flyquest-red&map=haven", "#brief-map"],
]) {
  test(`map redraws to its independent area after resizing ${url}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(url);
    const canvas = page.locator(selector);
    await expect(canvas).toBeVisible();
    const skip = page.locator('[data-action="coach-skip"]');
    if (await skip.isVisible()) await skip.click();
    const before = await canvas.evaluate((element) => element.getBoundingClientRect().width);
    await page.setViewportSize({ width: 1440, height: 900 });
    await expect.poll(() => canvas.evaluate(fillsItsArea)).toBe(true);
    expect(await canvas.evaluate((element) => element.getBoundingClientRect().width)).toBeGreaterThan(before);
    if (selector === "#brief-map") {
      await expect.poll(() => page.locator("#brief-map-print").evaluate((element: HTMLCanvasElement) => [element.width, element.height]))
        .toEqual(await canvas.evaluate((element: HTMLCanvasElement) => [element.width, element.height]));
    }
  });
}