import { expect, test } from "@playwright/test";
import { defaultSituation, siteRanking, sumCells, type SituationCube } from "../src/situations";

for (const [team, map] of [["flyquest-red", "haven"], ["g2-esports", "abyss"]]) {
  test(`situations and map pool use aggregates for ${team}`, async ({ page, request }) => {
    const teamData = await (await request.get(`/data/teams/${team}/${map}.json`)).json();
    const profile = await (await request.get(`/data/teams/${team}/profile.json`)).json();
    const cube = teamData.situations as SituationCube;
    await page.goto(`/?team=${team}&map=${map}&view=situations`);
    const initial = sumCells(cube, defaultSituation);
    await expect(page.locator(".situation-result")).toContainText(`${initial.won} of ${initial.n} rounds`);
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