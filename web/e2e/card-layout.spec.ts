import { expect, test } from "@playwright/test";

test("desktop card details, controls, pickers and analysis panel follow the matchday layout", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = ["Alarmbot", "Nanoswarm"].map((ability, index) => ({
      feature: "c", kind: "utility", title: ability, headline: `Cast from B Site · ${ability}`,
      spot: "B Site", player: "Fake player", agent: "killjoy", ability: ability.toLowerCase(),
      plan: "If the utility appears, clear it.", detail: "Fake detail", action: "Clear it.", use_today: true, k: 8, n: 10, rate: index ? 0.57 : 0.8,
      league_rate: 0.2, matches_seen: 6, score: 3 - index,
      watch: [{ opponent: "Fake opponent", event: "Fake event", date: "2026-01-01", map_number: 1, round_number: 4 }],
      layer: { grid: 1, cells: [], spot: null, site: null },
    }));
    data.utility = data.today;
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  const card = page.locator(".today-section .today-card").first();
  const also = card.locator(".today-also");
  await expect(also).toHaveText("Also from B Site: Nanoswarm · 57% vs league 20% (8 of 10 rounds). Clear it.");
  await expect(also.locator(".also-rate")).toHaveText("57%");
  expect(await also.locator(".also-rate").evaluate((el) => ({ size: getComputedStyle(el).fontSize, width: el.getBoundingClientRect().width }))).toEqual({ size: "34px", width: expect.any(Number) });
  expect((await also.locator(".also-rate").boundingBox())!.width).toBeGreaterThan(35);
  expect((await also.locator(".also-rate").boundingBox())!.x + (await also.locator(".also-rate").boundingBox())!.width).toBeLessThanOrEqual((await also.locator(".also-copy").boundingBox())!.x);
  await expect(also.locator(".also-title")).toHaveCSS("font-weight", "600");
  await also.locator(".also-rate").evaluate((element) => { element.textContent = "100%"; });
  expect((await also.locator(".also-rate").boundingBox())!.x + (await also.locator(".also-rate").boundingBox())!.width).toBeLessThanOrEqual((await also.locator(".also-copy").boundingBox())!.x);
  await expect(card.locator(".metric-count")).toHaveText(" · 8 of 10 rounds · 6 matches");
  await expect(card.locator(".metric-value")).toHaveText(["8 of 10", "6"]);
  await expect(card.locator(".metric-value").first()).toHaveCSS("font-size", "19px");
  await expect(card.locator('.metric-count [aria-hidden="true"]')).toHaveCount(2);
  const buttons = card.locator('.today-actions > button, .today-actions summary, .today-actions .coach-toggle');
  const sizes = await buttons.evaluateAll((nodes) => nodes.map((node) => ({ width: node.getBoundingClientRect().width, height: node.getBoundingClientRect().height })));
  expect(sizes).toHaveLength(3);
  expect(Math.max(...sizes.map((size) => size.width)) - Math.min(...sizes.map((size) => size.width))).toBeLessThan(1);
  expect(sizes.every((size) => size.height === 36)).toBe(true);
  await card.getByRole("button", { name: "Rate, pin or note" }).click();
  expect((await card.locator(".coach-card-actions").boundingBox())!.width).toBeCloseTo((await card.locator(".today-actions").boundingBox())!.width, 0);
  const picker = page.locator('select[name="team"]');
  expect(await picker.evaluate((el: HTMLSelectElement) => {
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d")!;
    context.font = getComputedStyle(el).font;
    return el.getBoundingClientRect().width - context.measureText(el.selectedOptions[0].textContent || "").width;
  })).toBeLessThan(50);
  const tabs = page.locator(".tabs");
  const content = page.locator(".tab-content");
  expect((await tabs.boundingBox())!.x + (await tabs.boundingBox())!.width).toBeLessThanOrEqual((await content.boundingBox())!.x);
  expect(await tabs.evaluate((el) => getComputedStyle(el).flexDirection)).toBe("column");
});

test("three cards show their evidence in the new desktop grid", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = ["Garage", "Site", "Mid"].map((spot, index) => ({
      feature: "c", kind: "utility", title: `${spot} utility`, headline: `Cast from ${spot} · Turret`,
      line: "Fake aggregate read", plan: `Clear ${spot} utility before committing to the site.`,
      use_today: true, k: 8, n: 10, rate: 0.8, league_k: 2, league_n: 10, league_rate: 0.2,
      score: 3 - index, watch: [
        { opponent: "Fake opponent", event: "Fake event", date: "2026-01-01", map_number: 1, round_number: 4 },
        { opponent: "Fake older", event: "Fake event", date: "2025-01-01", map_number: 2, round_number: 8 },
      ],
      layer: { grid: 1, cells: [], spot: null, site: null },
    }));
    data.utility = data.today;
    data.weak_spots = [{ ...data.today[0], feature: "f", kind: "weak_spot", title: "Fake weak spot", headline: "Fake weak spot" }];
    data.attack_plan = [];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  const cards = page.locator(".today-section .today-card");
  await expect(cards).toHaveCount(3);
  await expect(cards.first().locator(".recommendation-plan")).toHaveText("Clear Garage utility before committing to the site.");
  await expect(cards.first().locator(".today-line")).toHaveText("Turret cast from Garage");
  await expect(cards.first().locator(".today-metric strong")).toHaveText("80% vs league 20%");
  await expect(cards.first().locator(".today-seen")).toHaveText("Seen: vs Fake opponent · Fake event · Map 1 · Round 4");
  await expect(cards.first().locator(".on-map-tag")).toBeVisible();
  expect(await cards.first().evaluate((card) => {
    const plan = card.querySelector(".recommendation-plan")!;
    const title = card.querySelector(".today-title-row")!;
    const seen = card.querySelector(".today-seen")!;
    const watch = card.querySelector('[data-action="watch"]')!;
    return [title, plan, seen].every((element, index, list) =>
      Boolean(element.compareDocumentPosition([...list.slice(1), watch][index]) & Node.DOCUMENT_POSITION_FOLLOWING));
  })).toBe(true);
  const boxes = await cards.evaluateAll((elements) => elements.map((element) => {
    const box = element.getBoundingClientRect();
    return { height: box.height, bottom: box.bottom, x: box.x, y: box.y };
  }));
  console.log("Card measurements (1280x800):", JSON.stringify(boxes));
  expect(boxes.every((box) => box.height > 0 && box.bottom > box.y)).toBe(true);
  expect(boxes[0].y).toBe(boxes[1].y);
  expect(boxes[2].y).toBeGreaterThan(boxes[0].y);
  await expect(page.locator(".topbar .app-logo")).toHaveCount(1);
  await expect(page.locator(".topbar .brand-name")).toHaveText("Tested Reads");
  await expect(page.locator('link[rel="icon"][type="image/svg+xml"]')).toHaveCount(1);
  expect(await page.locator("body").evaluate((body) => getComputedStyle(body).backgroundColor)).toBe("rgb(11, 11, 13)");
  for (const card of await cards.all()) {
    await expect(card.locator(".ability-icon").first()).toBeVisible();
    await expect(card.locator(".big-rate")).toHaveText(/^\d+%$/);
  }
  expect(await page.locator(".today-section .today-card, .topbar-actions button, .today-actions button, .today-actions summary").evaluateAll((nodes) => nodes.every((node) => getComputedStyle(node).borderTopWidth === "0px"))).toBe(true);
  await cards.first().getByRole("button", { name: "Rounds to watch" }).click();
  await expect(page.locator(".today-section > .watch-panel .watch-row")).toHaveCount(2);
  await page.locator('.tab-button[data-tab="weak_spots"]').click();
  const weak = page.locator('.tab-content .today-card').filter({ hasText: "Fake weak spot" });
  await expect(weak.locator(".big-rate")).toHaveCSS("font-size", "72px");
  await expect(weak.locator(".big-rate")).toHaveCSS("color", "rgb(244, 244, 246)");
  await expect(weak.locator(".bar-track:not(.league) i")).toHaveCSS("background-color", "rgb(244, 244, 246)");
  await expect(weak.locator(".recommendation-plan")).toHaveText("Clear Garage utility before committing to the site.");
  await expect(weak.locator(".today-seen")).toHaveText("Seen: vs Fake opponent · Fake event · Map 1 · Round 4");
  await weak.getByRole("button", { name: "Rate, pin or note" }).click();
  await weak.getByRole("button", { name: "Pin to brief" }).click();
  await expect(weak.locator(".coach-mark")).toHaveAttribute("aria-label", "Pinned");
  await weak.getByRole("button", { name: "Useful", exact: true }).click();
  await expect(weak.getByRole("button", { name: "Useful", exact: true })).toHaveCSS("background-color", "rgb(212, 255, 63)");
  await expect(weak.getByRole("button", { name: "Useful", exact: true })).toHaveCSS("border-top-width", "0px");
  await expect(weak.locator(".coach-mark")).toHaveAttribute("aria-label", "Rated and Pinned");
  await expect(weak.locator(".coach-mark")).toHaveAttribute("title", "Pinned");
  await weak.getByRole("button", { name: "Note", exact: true }).click();
  await weak.getByRole("textbox").fill("Fake coach note");
  await weak.getByRole("textbox").blur();
  await expect(weak.locator(".coach-note")).toHaveText("Fake coach note");
  await weak.getByRole("button", { name: "Rate, pin or note" }).click();
  await expect(weak.getByRole("button", { name: "Rate, pin or note" })).toHaveAttribute("aria-expanded", "false");
  await expect(weak.getByRole("button", { name: "Pin to brief", includeHidden: true })).toBeHidden();
});

test("FlyQuest Red Haven shows the comparison and measured route on the map and brief", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/?team=flyquest-red&map=haven");
  const first = page.locator(".today-section .today-card").first();
  await expect(first.locator(".today-line")).toContainText("cast from");
  await expect(first.locator(".today-metric strong")).toHaveText(/^\d+% vs league \d+%$/);
  await expect(first.locator(".today-metric")).toContainText(/\d+ of \d+ rounds · \d+ matches/);
  await expect(first.locator(".utility-route")).toContainText(/Route in: .+ · \d+ of \d+ attacker moves into/);
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-route", "true");
  await expect(page.locator(".map-legend")).toContainText("→ route in: most common attacker move into the spot");
  await expect(page.locator(".map-legend .marker-key-symbol")).toHaveCSS("color", "rgb(212, 255, 63)");
  await expect(page.locator(".map-legend .route-key-symbol")).toHaveCSS("color", "rgb(255, 255, 255)");
  console.log("FlyQuest Red · Haven:", await first.locator(".today-line").innerText(), "|", await first.locator(".today-metric").innerText(), "|", await first.locator(".utility-route").innerText());
  const route = await first.locator(".utility-route").innerText();
  await page.goto("/?view=brief&team=flyquest-red&map=haven");
  await expect(page.locator(".brief-card .utility-route").first()).toHaveText(route);
  await expect(page.locator("#brief-map")).toHaveAttribute("data-route", "true");
  await expect(page.locator(".brief-legend")).toContainText("◎ cast from: where the player stood when casting");
});

test("on-map cards fill the row at desktop widths and stack on mobile", async ({ page }) => {
  let count = 2;
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [1, 2, 3].slice(0, count).map((number) => ({
      feature: "c", title: `Fake ${number}`, spot: `Spot ${number}`, score: 4 - number,
      k: 7, n: 10, plan: "Clear the setup.", watch: [1, 2, 3].map((round_number) => ({
        opponent: "Fake Rival", event: "Fake Event", date: "2025-01-01", map_number: 1, round_number,
      })),
    }));
    await route.fulfill({ response, json: data });
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  for (const expected of [2, 3]) {
    count = expected;
    if (expected === 3) await page.reload();
    const grid = page.locator(".on-map-grid");
    const cards = grid.locator(".today-card");
    await expect(cards).toHaveCount(expected);
    const dimensions = await cards.evaluateAll((elements) => elements.map((el) => ({ x: el.getBoundingClientRect().x, y: el.getBoundingClientRect().y, width: el.getBoundingClientRect().width, right: el.getBoundingClientRect().right })));
    expect(new Set(dimensions.map((box) => box.y)).size).toBe(expected === 2 ? 1 : 2);
    expect(Math.abs(dimensions[0].width - dimensions.at(-1)!.width)).toBeLessThan(1);
    expect(Math.abs((await grid.boundingBox())!.x + (await grid.boundingBox())!.width - dimensions[1].right)).toBeLessThan(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1280);
  }
  await page.locator(".on-map-grid .today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
  await expect(page.locator(".today-section > .watch-panel .watch-row")).toHaveCount(3);
  await page.setViewportSize({ width: 390, height: 900 });
  const y = await page.locator(".on-map-grid .today-card").evaluateAll((elements) => elements.map((el) => el.getBoundingClientRect().y));
  expect(new Set(y).size).toBe(3);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});