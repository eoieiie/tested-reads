import { expect, test } from "@playwright/test";
import { defaultSituation, siteRanking, sumCells, type SituationCube } from "../src/situations";

for (const [team, map, group] of [["flyquest-red", "haven", "Game Changers"], ["g2-esports", "abyss", "VCT"]]) {
  test(`headline explains the match test for ${group}`, async ({ page }) => {
    await page.goto(`/?team=${team}&map=${map}`);
    const index = await (await page.request.get("/data/index.json")).json();
    const rounds = index.headline[group === "VCT" ? "vct" : "gc"].n.toLocaleString("en-US");
    await expect(page.locator(".kpi-strip")).toContainText(`match test · all utility reads, ${rounds} rounds, vs league in each team's latest match · ${group}`);
    const headline = await page.locator(".kpi-highlight").innerText();
    await expect(page.locator(".side-nav-summary")).toContainText(`${headline} match test · 46 teams`);
  });
  if (group === "Game Changers") {
    test("first read identifies the habit rate and cast-spot area", async ({ page }) => {
      await page.goto(`/?team=${team}&map=${map}`);
      const card = page.locator(".today-card").first();
      await expect(card.locator(".habit-rate-label")).toHaveText("Habit rate");
      await expect(card.locator(".comparison-suffix")).toContainText("vs league");
      await expect(card.locator(".recommendation-plan")).toContainText("area around C Garage");
      await expect(page.locator(".kpi-strip")).toContainText("match test ·");
    });
  }
}

for (const [team, map] of [["flyquest-red", "haven"], ["g2-esports", "abyss"]]) {
  test(`situations and map pool use aggregates for ${team}`, async ({ page, request }) => {
    const teamData = await (await request.get(`/data/teams/${team}/${map}.json`)).json();
    const profile = await (await request.get(`/data/teams/${team}/profile.json`)).json();
    const cube = teamData.situations as SituationCube;
    await page.goto(`/?team=${team}&map=${map}&view=situations`);
    const initial = sumCells(cube, defaultSituation);
    await expect(page.locator(".situation-result")).toContainText(`${initial.won} of ${initial.n} rounds`);
    await expect(page.locator(".situation-column").getByRole("heading", { name: "Attack win rate after planting" })).toBeVisible();
    await page.locator('[data-action="situation-filter"][data-dimension="side"][data-value="attack"]').click();
    await expect(page.locator(".situation-column").getByRole("heading", { name: "Plant share by site" })).toBeVisible();
    await page.locator('[data-action="situation-filter"][data-dimension="side"][data-value="defence"]').click();
    if (team === "flyquest-red") {
      await expect(page.locator(".situations-page .scope-meta")).toContainText("7 matches on Haven");
      await expect(page.locator(".situations-page .scope-meta")).toContainText("88 defence");
      await expect(page.locator(".situation-result")).toContainText("of 88 rounds");
      await page.goto(`/?team=${team}&map=${map}&view=operator`);
      await expect(page.locator(".operator-summary .scope-meta")).toContainText("48 of 153 defence rounds");
      await expect(page.locator(".operator-summary .scope-meta")).toContainText("13 matches on Haven");
      await page.goto(`/?team=${team}&map=${map}&view=situations`);
    }
    const ranked = siteRanking(initial, "defence");
    for (let i = 0; i < ranked.length; i++) {
      await expect(page.locator(".site-row").nth(i)).toContainText(`Attackers won ${ranked[i].wins} of ${ranked[i].plants} rounds after planting ${ranked[i].site}`);
    }
    await expect(page.getByText("Right after a timeout", { exact: true })).toBeVisible();
    await expect(page.locator(".situation-column")).toContainText(`${profile.after_timeout.won} of ${profile.after_timeout.n} rounds`);
    await page.locator('[data-action="situation-filter"][data-dimension="buy"][data-value="full"]').click();
    await page.locator('[data-action="situation-filter"][data-dimension="score"][data-value="behind"]').click();
    const filtered = sumCells(cube, { ...defaultSituation, buy: "full", score: "behind" });
    await expect(page.locator(".situation-result")).toContainText(`${filtered.won} of ${filtered.n} rounds`);
    expect(new URL(page.url()).searchParams.get("sit")).toBe("defence,any,full,behind,any");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.reload();
    await expect(page.getByRole("button", { name: "Defence · Full buy · Behind" })).toBeVisible();
    await expect(page.locator(".situation-result")).toContainText(`${filtered.won} of ${filtered.n} rounds`);
    if (team === "flyquest-red") {
      for (const [dimension, value] of [["side", "attack"], ["round", "pistol"], ["round", "second"], ["round", "gun"], ["buy", "eco"], ["buy", "force"], ["score", "ahead"]]) {
        await page.locator(`[data-action="situation-filter"][data-dimension="${dimension}"][data-value="${value}"]`).click();
        await page.getByRole("button", { name: "Save", exact: true }).click();
      }
      await expect(page.locator(".saved-situations button")).toHaveCount(9);
      await expect(page.getByRole("button", { name: "Save", exact: true })).toBeDisabled();
    }
    const popupPromise = page.waitForEvent("popup");
    await page.getByRole("button", { name: "Brief", exact: true }).click();
    const brief = await popupPromise;
    await expect(brief.locator(".brief-situations")).toContainText(`Defence · Full buy · Behind · ${filtered.won} of ${filtered.n} rounds`);
    if (team === "flyquest-red") await expect(brief.locator(".brief-situations div")).toHaveCount(8);
    for (const size of ["A4", "Letter"]) {
      await brief.addStyleTag({ content: `@page { size: ${size} landscape; }` });
      await brief.emulateMedia({ media: "print" });
      await brief.setViewportSize(size === "A4" ? { width: 1122, height: 794 } : { width: 1056, height: 816 });
      const pdf = await brief.pdf({ printBackground: true, preferCSSPageSize: true });
      expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
    }
    await page.goto(`/?team=${team}&map=${map}&view=pool`);
    for (const [name, result] of Object.entries(profile.map_pool) as [string, { played: number; won: number }][]) {
      const row = page.locator(`.pool-row[data-map="${name}"]`);
      await expect(row).toContainText(`${result.played} played · ${result.won} won`);
    }
    if (profile.veto) await expect(page.locator(".pool-row").first()).toContainText("banned");
    const nextMap = await page.locator(".pool-row:not(.selected)").first().getAttribute("data-map");
    if (nextMap) {
      await page.locator(`.pool-row[data-map="${nextMap}"]`).click();
      await expect(page).toHaveURL(new RegExp(`map=${nextMap}`));
      await expect(page.locator(`.pool-row[data-map="${nextMap}"]`)).toHaveClass(/selected/);
    }
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.locator('.side-nav-item[data-view="situations"]').click();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.locator('.side-nav-item[data-view="pool"]').click();
    }
  });
}

test("desktop pool rows stay compact with names, results and VCT veto pills", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto("/?team=flyquest-red&map=haven&view=pool");
  await expect(page.getByRole("heading", { name: "Compositions on Haven" })).toBeVisible();
  expect((await page.locator(".pool-page").boundingBox())!.width).toBeLessThanOrEqual(1100);
  for (const row of await page.locator(".pool-row").all()) {
    const rowBox = (await row.boundingBox())!;
    const name = (await row.locator(".pool-name").boundingBox())!;
    const record = (await row.locator(".pool-record").boundingBox())!;
    const rate = (await row.locator(".pool-rate").boundingBox())!;
    const bar = (await row.locator(".comparison-bar").boundingBox())!;
    expect(rowBox.height).toBeLessThanOrEqual(72);
    expect(Math.abs(name.y - record.y)).toBeLessThan(12);
    expect(rate.x).toBeGreaterThan(record.x);
    expect(bar.x).toBeGreaterThan(rate.x);
  }
  await page.goto("/?team=g2-esports&map=abyss&view=pool");
  for (const row of await page.locator(".pool-row").all()) {
    await expect(row.locator(".pool-veto small")).toHaveCount(2);
    await expect(row.locator(".pool-veto")).toContainText("banned");
    await expect(row.locator(".pool-veto")).toContainText("picked");
    expect((await row.boundingBox())!.height).toBeLessThanOrEqual(72);
  }
  await page.goto("/?team=flyquest-red&map=haven&tab=overview");
  await expect(page.locator(".side-nav")).toBeVisible();
});