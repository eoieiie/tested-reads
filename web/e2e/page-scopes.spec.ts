import { expect, test } from "@playwright/test";
import { formatScope, formatScopePeriod } from "../src/brief";

test("each page and the brief use the contributing match scope", async ({ page, request }) => {
  const data = await (await request.get("/data/teams/flyquest-red/haven.json")).json();
  const profile = await (await request.get("/data/teams/flyquest-red/profile.json")).json();
  const index = await (await request.get("/data/index.json")).json();
  const roster = await (await request.get(`/data/${index.players.gc}`)).json();
  const readsPeriod = "7 matches · Feb 2026 – Jun 2026";
  expect(formatScopePeriod(data.situations.scope)).toBe(readsPeriod);
  expect(formatScopePeriod(data.operator_scope)).toBe("13 matches · May 2025 – Jul 2026");
  expect(profile.scope).toBeTruthy();
  expect(roster.scope).toBeTruthy();
  await page.goto("/?team=flyquest-red&map=haven");
  const period = page.locator(".hero .selection-period");
  await expect(period).toHaveText(readsPeriod);
  for (const view of ["attack", "utility", "habits", "situations"]) {
    const item = page.locator(`.side-nav-item[data-view="${view}"]`);
    if (await item.count()) {
      await item.click();
      await expect(period).toHaveText(readsPeriod);
    }
  }
  await expect(page.locator('.side-nav-item[data-view="situations"]')).toBeVisible();
  await page.locator('.side-nav-item[data-view="situations"]').click();
  await expect(period).toHaveText(readsPeriod);
  await page.locator('.side-nav-item[data-view="operator"]').click();
  await expect(period).toHaveText("13 matches · May 2025 – Jul 2026");
  await page.locator('.side-nav-item[data-view="pool"]').click();
  await expect(period).toHaveText(formatScopePeriod(profile.scope));
  await page.locator('.side-nav-item[data-view="players"]').click();
  await expect(period).toHaveText(formatScopePeriod(roster.scope));
  await page.goto("/?view=brief&team=flyquest-red&map=haven");
  await expect(page.locator(".brief-header .selection-period")).toHaveText(readsPeriod);

  const vct = await (await request.get("/data/teams/g2-esports/abyss.json")).json();
  expect(vct.situations.scope).toBeTruthy();
  await page.goto("/?team=g2-esports&map=abyss&view=situations");
  await expect(page.locator(".hero .selection-period")).toHaveText(formatScopePeriod(vct.situations.scope));
});

test("per-map Operator scope matches the displayed defence rounds", async ({ page, request }) => {
  for (const [index, map] of ["ascent", "haven", "lotus", "pearl", "split"].entries()) {
    const data = await (await request.get(`/data/teams/shopify-rebellion-gold/${map}.json`)).json();
    expect(data.operator.fallback === "all_maps").toBe(data.operator.defence_rounds.operator_k < 8);
    expect(data.operator_scope.rounds).toBe(data.operator.defence_rounds.operator_n);
    await page.goto(`/?team=shopify-rebellion-gold&map=${map}&view=operator`);
    const mapScope = formatScope(data.operator_scope, map[0].toUpperCase() + map.slice(1));
    await expect(page.locator(".operator-summary .scope-meta").filter({ hasText: mapScope }), `map index ${index}`).toContainText(mapScope);
  }
});

test("all-map Operator fallback reports its own match scope", async ({ page, request }) => {
  test.setTimeout(60_000);
  const index = await (await request.get("/data/index.json")).json();
  let selected: { team: string; map: string; data: any } | undefined;
  for (const team of [...index.groups.gc, ...index.groups.vct]) {
    for (const map of team.maps) {
      const data = await (await request.get(`/data/teams/${team.slug}/${map.map}.json`)).json();
      if (data.operator?.fallback === "all_maps" && data.operator.all_maps?.main_holder && data.operator_all_maps_scope?.rounds === data.operator.all_maps.defence_rounds.operator_n) {
        selected = { team: team.slug, map: map.map, data };
        break;
      }
    }
    if (selected) break;
  }
  expect(selected).toBeTruthy();
  const { team, map, data } = selected!;
  await page.goto(`/?team=${team}&map=${map}&view=operator`);
  await expect(page.locator(".hero .selection-period")).toHaveText(formatScopePeriod(data.operator_all_maps_scope));
  await expect(page.locator(".operator-summary .scope-meta").first()).toContainText(formatScope(data.operator_all_maps_scope, "all maps"));
  const holder = data.operator.all_maps.main_holder;
  const share = Math.round(100 * holder.k / holder.n);
  await expect(page.locator('.side-nav-item[data-view="operator"]')).toHaveAccessibleName(`Operator, ${share}% main holder`);
});

test("older exports without scopes keep their legacy period", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.data_period = { start: "2025-01-01", end: "2025-08-31" };
    if (data.situations) delete data.situations.scope;
    delete data.operator_scope;
    delete data.operator_all_maps_scope;
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await expect(page.locator(".hero .selection-period")).toHaveText("Matches Jan 2025 – Aug 2025");
  await page.locator('.side-nav-item[data-view="operator"]').click();
  await expect(page.locator(".hero .selection-period")).toHaveText("Matches Jan 2025 – Aug 2025");
  await page.goto("/?data=fake&view=brief&team=fake-bravo&map=fakemapa");
  await expect(page.locator(".brief-header .selection-period")).toHaveText("Matches Jan 2025 – Aug 2025");
});

for (const width of [1440, 1280, 390]) {
  test(`Operator menu describes its share without overlap at ${width}px`, async ({ page, request }) => {
    const data = await (await request.get("/data/teams/flyquest-red/haven.json")).json();
    const holder = data.operator.main_holder;
    const percent = `${Math.round(100 * holder.k / holder.n)}%`;
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/?team=flyquest-red&map=haven");
    const item = page.locator('.side-nav-item[data-view="operator"]');
    await expect(item).toHaveAccessibleName(`Operator, ${percent} main holder`);
    await expect(item.locator("strong")).toHaveText(percent);
    await expect(item.locator("small")).toHaveText("main holder");
    await item.scrollIntoViewIfNeeded();
    const box = (await item.boundingBox())!;
    const title = (await item.locator(".side-nav-title").boundingBox())!;
    const number = (await item.locator("strong").boundingBox())!;
    const label = (await item.locator("small").boundingBox())!;
    expect(box.height).toBe(44);
    expect(label.x).toBeGreaterThanOrEqual(box.x);
    expect(label.x + label.width).toBeLessThanOrEqual(box.x + box.width);
    expect(label.y).toBeGreaterThanOrEqual(box.y);
    expect(label.y + label.height).toBeLessThanOrEqual(box.y + box.height);
    expect(label.x).toBeGreaterThanOrEqual(title.x + title.width);
    if (width >= 1024) expect(label.y).toBeGreaterThanOrEqual(number.y + number.height - 1);
    else expect(Math.abs(label.y - number.y)).toBeLessThan(4);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}