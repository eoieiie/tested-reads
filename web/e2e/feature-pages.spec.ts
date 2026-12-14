import { expect, test, type Page } from "@playwright/test";

async function installCards(page: Page): Promise<void> {
  await page.route("**/data-fake/teams/fake-alpha/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = ["One", "Two", "Three", "Four"].map((title, index) => ({
      feature: "c", kind: "utility", title, headline: title, line: "Fake aggregate read", side: "their_defence",
      use_today: true, k: 8, n: 10, rate: 0.8, league_k: 2, league_n: 10, league_rate: 0.2,
      score: 4 - index, watch: Array.from({ length: 8 }, (_, round) => ({
        event: "Fake event", date: `2026-01-0${round + 1}`, map_number: 1, round_number: round + 1,
      })), layer: { grid: 1, cells: [], spot: null, site: null },
    }));
    data.utility = data.today;
    data.situations = { dims: ["side", "round", "buy", "score", "ults"], fields: [], sites: ["A"], cells: [["defence", "gun", "full", "tied", "1", 10, 6, 2, 4, 3, [5], [2], [1], [1]]] };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/teams/fake-alpha/profile.json", (route) => route.fulfill({ json: { map_pool: { fakemapa: { played: 2, won: 1 } }, after_timeout: { n: 0, won: 0 }, league_after_timeout: { n: 0, won: 0 } } }));
}

test("KPI strip reflects the index and menu pages follow browser history", async ({ page, request }) => {
  const index = await (await request.get("/data-fake/index.json")).json();
  await installCards(page);
  await page.goto("/?data=fake&team=fake-alpha");
  const team = await page.locator('select[name="team"]').inputValue();
  const group = index.groups.vct.some((entry: { slug: string }) => entry.slug === team) ? "vct" : "gc";
  const values = page.locator(".kpi-strip strong");
  await expect(values.nth(0)).toHaveText((index.coverage.vct.series + index.coverage.gc.series).toLocaleString("en-US"));
  await expect(values.nth(1)).toHaveText((index.coverage.vct.rounds + index.coverage.gc.rounds).toLocaleString("en-US"));
  const difference = index.headline[group].difference;
  await expect(values.nth(2)).toHaveText(difference === null ? "—" : `${difference >= 0 ? "+" : ""}${(difference * 100).toFixed(1)}pp`);
  await expect(values.nth(3)).toHaveText(String(index.groups.vct.length + index.groups.gc.length));
  await expect(page.getByRole("navigation", { name: "Pages" })).toBeVisible();
  await expect(page.locator('.side-nav-item[data-view="today"] strong')).toHaveText(String(await page.locator('.today-card[data-card-location="today"]').count()));
  await expect(page.locator('.side-nav-item[data-view="situations"] strong')).toHaveText("10");
  await expect(page.locator('.side-nav-item[data-view="pool"] strong')).toHaveText("1");
  await page.locator('.side-nav-item[data-view="today"]').focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.locator('.side-nav-item[data-view="utility"]')).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/view=utility/);
  await page.locator('.side-nav-item[data-view="situations"]').click();
  await expect(page).toHaveURL(/view=situations/);
  await expect(page.locator('.side-nav-item[data-view="situations"]')).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".situation-result")).toContainText("6 of 10 rounds");
  await page.locator('.side-nav-item[data-view="pool"]').click();
  await expect(page.locator(".pool-row")).toHaveCount(1);
  await expect(page.locator(".pool-row")).toContainText("fakemapa");
  await page.locator('.side-nav-item[data-view="today"]').click();
  for (const item of await page.locator('.side-nav-item[data-action="view"]').all()) {
    const view = await item.getAttribute("data-view");
    await item.click();
    await expect(page).toHaveURL(new RegExp(`view=${view}`));
    await expect(page.locator(`.side-nav-item[data-view="${view}"]`)).toHaveAttribute("aria-current", "page");
    await expect(page.locator(`.side-nav-item[data-view="${view}"]`)).toHaveCSS("font-family", /Barlow/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1280);
  }
  await page.goBack();
  await expect(page.locator('.side-nav-item[aria-current="page"]')).toBeVisible();
  const previous = new URL(page.url()).searchParams.get("view");
  await page.goForward();
  expect(new URL(page.url()).searchParams.get("view")).not.toBe(previous);
  await page.goto("/?data=fake&team=fake-alpha&tab=weak_spots");
  await expect(page.locator('.side-nav-item[data-view="habits"]')).toHaveAttribute("aria-current", "page");
  await page.goto("/?data=fake&team=fake-alpha&tab=players");
  await expect(page.locator('.side-nav-item[data-view="players"]')).toHaveAttribute("aria-current", "page");
  const popupPromise = page.waitForEvent("popup");
  await page.locator('.side-nav-item[data-view="brief"]').click();
  const popup = await popupPromise;
  await expect(popup.locator(".brief-page")).toBeVisible();
  await popup.reload();
  await expect(popup.locator(".brief-page")).toBeVisible();
  await expect(popup).toHaveURL(/view=brief/);
});

test("selected read shows six newest rounds and can expand the list", async ({ page }) => {
  await installCards(page);
  await page.goto("/?data=fake&team=fake-alpha");
  const mapHeight = (await page.locator(".map-panel").boundingBox())!.height;
  await page.locator('.today-card[data-card-location="today"]').first().getByRole("button", { name: "Rounds to watch" }).click();
  await expect(page.locator(".watch-row")).toHaveCount(6);
  await expect(page.locator(".watch-match-header").first()).toContainText("2026-01-08");
  await expect(page.locator(".watch-match-header").last()).toContainText("2026-01-03");
  await page.getByRole("button", { name: "Show all", exact: true }).click();
  await expect(page.locator(".watch-row")).toHaveCount(8);
  expect((await page.locator(".map-panel").boundingBox())!.height).toBe(mapHeight);
});

test("hidden reads survive reload and can be restored", async ({ page }) => {
  await installCards(page);
  await page.goto("/?data=fake&team=fake-alpha");
  const card = page.locator('.today-card[data-card-location="today"]').first();
  const title = await card.locator(".today-line").textContent();
  await card.locator('[data-action="coach-toggle"]').click();
  await card.getByRole("button", { name: "Hide", exact: true }).click();
  await expect(page.locator('.today-card[data-card-location="today"] .today-line').filter({ hasText: title! })).toHaveCount(0);
  await expect(page.locator('.today-card[data-card-location="today"] .today-line')).toHaveCount(3);
  await page.reload();
  await page.getByRole("button", { name: /Hidden \(1\) · Show/ }).click();
  await page.getByRole("button", { name: "Unhide" }).click();
  await expect(page.locator('.today-card[data-card-location="today"] .today-line').first()).toHaveText(title!);
});

for (const viewport of [{ width: 1440, height: 900 }, { width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test(`cards fit their content at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await installCards(page);
    await page.goto("/?data=fake&team=fake-alpha");
    await expect(page.locator('.today-card[data-card-location="today"]').first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
    const gaps = await page.locator('.today-card[data-card-location="today"]').evaluateAll((cards) => cards.map((card) => {
      const visible = [...card.querySelectorAll("button, p, span")].filter((node) => node.getClientRects().length && node.textContent?.trim());
      return card.getBoundingClientRect().bottom - Math.max(...visible.map((node) => node.getBoundingClientRect().bottom));
    }));
    for (const gap of gaps) expect(gap).toBeLessThanOrEqual(40);
    await expect(page.locator(".big-rate").first()).toHaveCSS("letter-spacing", "-0.5px");
    await expect(page.locator(".big-rate").first()).toHaveCSS("font-family", /Barlow/);
    for (const item of await page.locator('.side-nav-item[data-action="view"]').all()) {
      await item.click();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
    }
  });
}