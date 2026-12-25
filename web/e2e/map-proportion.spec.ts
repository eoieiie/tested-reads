import { expect, test } from "@playwright/test";

for (const [view, url, widths] of [
  ["first-screen", "/", [1920, 1699, 1440, 1280, 1180, 1024, 768, 390]],
  ["players", "/?team=flyquest-red&map=haven&tab=players", [1024]],
] as const) {
  for (const width of widths) {
    test(`the ${view} map keeps its proportions at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 1920 ? 1080 : 900 });
      await page.goto(url);
      const canvas = page.locator("#map-canvas");
      await expect(canvas).toBeVisible();
      await expect.poll(async () => {
        const box = await canvas.boundingBox();
        return box ? Math.abs(box.width / box.height - 1) : 1;
      }).toBeLessThan(0.06);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    });
  }
}
