import { expect, test, type Page } from "@playwright/test";

test("map labels use the app font even when it arrives after the map", async ({ context }) => {
  await context.route("**/fonts/**", async (route) => { await new Promise((done) => setTimeout(done, 400)); await route.continue(); });
  const open = async (): Promise<Page> => {
    const page = await context.newPage();
    await page.goto("/?team=flyquest-red&map=pearl&view=today");
    await page.locator(".today-card").first().waitFor();
    await page.evaluate(() => document.fonts.ready);
    return page;
  };
  const picture = (page: Page): Promise<string> => page.locator("#map-canvas").evaluate((canvas) => (canvas as HTMLCanvasElement).toDataURL());
  const redrawn = await open();
  await redrawn.locator('.side-nav-item[data-view="players"]').click();
  await redrawn.locator('.side-nav-item[data-view="today"]').click();
  const wanted = await picture(redrawn);
  const first = await open();
  await expect.poll(() => picture(first), { message: "the first map is the one drawn with the font loaded" }).toBe(wanted);
});

test("a font that never arrives leaves the map drawn and the console clean", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/fonts/**", (route) => route.abort());
  await page.goto("/?team=flyquest-red&map=pearl&view=today");
  await page.locator(".today-card").first().waitFor();
  const drawn = (): Promise<boolean> => page.locator("#map-canvas").evaluate((canvas) => {
    const { width, height } = canvas as HTMLCanvasElement;
    return (canvas as HTMLCanvasElement).getContext("2d")!.getImageData(0, 0, width, height).data.some((value) => value > 0);
  });
  await expect.poll(drawn).toBe(true);
  await page.waitForTimeout(500);
  expect(errors, "a missing font is not a script error").toEqual([]);
});
