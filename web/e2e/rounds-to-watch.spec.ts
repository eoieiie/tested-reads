import { expect, test } from "@playwright/test";
import { mkdtemp, rm, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { formatScopePeriod } from "../src/brief";
import { densityLegendLabels, densityThresholds } from "../src/map";

test.afterEach(async ({ page }) => {
  for (const coverage of await page.locator(".other-map-grid .today-card .metric-group:last-child").all()) {
    await expect(coverage).not.toContainText(/\bof\s+\d+\s+matches?\b/i);
  }
});

test("default watch rows show each actual moment, not the utility window", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".topbar .brand")).toHaveText("Tested ReadsOpponent scouting");
  await expect(page.locator(".topbar .brand-mark")).toHaveCount(0);
  const alignment = await page.locator(".topbar").evaluate((bar) => {
    const heading = bar.querySelector(".brand")!.getBoundingClientRect();
    const controls = bar.querySelector(".topbar-actions")!.getBoundingClientRect();
    return { gap: controls.left - heading.right, verticalOffset: Math.abs(heading.top + heading.height / 2 - controls.top - controls.height / 2) };
  });
  expect(alignment.gap).toBeGreaterThanOrEqual(0);
  expect(alignment.verticalOffset).toBeLessThan(2);
  await page.locator(".today-section .today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
  const rows = page.locator(".today-section > .watch-panel .watch-row");
  await expect(rows.first()).toContainText(/(?:after|before) barriers drop/);
  for (const row of await rows.all()) await expect(row).not.toContainText("0:20 (");
});

test("error states keep a clear retry action and the new logo", async ({ page }) => {
  await page.route("**/data-fake/index.json", (route) => route.abort());
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await expect(page.locator(".error-state h1")).toHaveText("Data loading failed");
  await expect(page.locator(".error-state")).toContainText("Check the aggregate index, then try again.");
  await expect(page.locator(".brand-mark")).toHaveCount(0);
  await expect(page.locator(".error-state .app-logo")).toHaveCount(1);
  await page.unroute("**/data-fake/index.json");
  await page.locator(".error-state").getByRole("button", { name: "Retry" }).click();
  await expect(page.locator(".topbar .brand")).toHaveText("Tested ReadsOpponent scouting");
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", (route) => route.abort());
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await expect(page.locator(".error-state h1")).toHaveText("Data loading failed");
  await expect(page.locator(".error-state")).toContainText("Check that the aggregate export is available, then try again.");
  await expect(page.locator(".error-state .app-logo")).toHaveCount(1);
  await page.unroute("**/data-fake/teams/fake-bravo/fakemapa.json");
  await page.locator(".error-state").getByRole("button", { name: "Retry" }).click();
  await expect(page.locator(".topbar .brand")).toHaveText("Tested ReadsOpponent scouting");
});

test("watch rounds have one newest-first header per match", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [{ feature: "c", title: "Fake utility", headline: "Fake utility", line: "Fake detail", plan: "Fake plan",
      kind: "utility", side: "their_defence", k: 8, n: 10, league_k: 2, league_n: 10,
      league_rate: 0.2, score: 2, use_today: true, watch: [
      { match_group: 2, opponent: "Fake Older", event: "Fake Event", date: "2026-01-01", map: "Fake Map", map_number: 1, round_number: 3, t: 4, round_start_utc: "10:00" },
      { match_group: 1, opponent: "Fake Newer", event: "Fake Event", date: "2026-02-01", map: "Fake Map", map_number: 2, round_number: 8, t: -2, round_start_utc: "12:00" },
      { match_group: 1, opponent: "Fake Newer", event: "Fake Event", date: "2026-02-01", map: "Fake Map", map_number: 2, round_number: 7, t: 12, round_start_utc: "11:59" },
    ] }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await page.locator(".today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
  const groups = page.locator(".today-section > .watch-panel .watch-match");
  await expect(groups).toHaveCount(2);
  await expect(groups.locator(".watch-match-header")).toHaveText([
    "vs Fake Newer · Fake Event · 2026-02-01", "vs Fake Older · Fake Event · 2026-01-01",
  ]);
  await expect(groups.first().locator(".watch-row")).toHaveCount(2);
  await expect(groups.last().locator(".watch-row")).toHaveCount(1);
  await expect(groups.first().locator(".watch-row").first()).toContainText("2 s before barriers drop");
  await expect(groups.first().locator(".watch-row").first()).toContainText("round start 12:00 UTC");
});

test("default plans are distinct, details expand, and pages contain actual reads", async ({ page }) => {
  await page.goto("/");
  const cards = page.locator(".today-section .today-card");
  await expect(cards).toHaveCount(2);
  const plans = await cards.locator(".recommendation-plan").allTextContents();
  expect(new Set(plans).size).toBe(2);
  const index = await (await page.request.get("/data/index.json")).json();
  const exported = await (await page.request.get(`/data/teams/${index.default.team}/${index.default.map}.json`)).json();
  expect(plans).toEqual(exported.today.slice(0, 2).map((card: { plan: string }) => card.plan.replace(/ \(\d+ of \d+\): expect /, ": expect ")));
  await expect(cards.nth(1).locator(".today-also")).toContainText("Also from B Site");
  const detail = cards.first().locator(".recommendation-detail");
  await expect(detail).toBeHidden();
  await cards.first().locator("summary").click();
  await expect(detail).toBeVisible();
  await expect(detail).toContainText("before or within 20 s after barriers drop");
  const todayKeys = await cards.evaluateAll((elements) => elements.map((element) => element.getAttribute("data-item")));
  await expect(page.locator('.side-nav-item[data-view="utility"]')).toHaveCount(Number(exported.utility.length > 0));
  const pages = await page.locator('.side-nav-item[data-action="view"]').count();
  expect(pages).toBeGreaterThan(0);
  for (let index = 0; index < pages; index += 1) {
    const menuItem = page.locator('.side-nav-item[data-action="view"]').nth(index);
    await menuItem.click();
    const content = page.locator(".page-content");
    for (const pointer of await content.locator(".today-pointer").all()) {
      const pointerKey = await pointer.getAttribute("data-item");
      expect(todayKeys.filter((key) => key === pointerKey).length).toBeGreaterThan(0);
    }
  }
  await page.goto("/?team=flyquest-red&map=haven");
  const havenPlans = await cards.locator(".recommendation-plan").allTextContents();
  expect(havenPlans.join(" ")).toMatch(/Turret.*Alarmbot/i);
  await expect(cards.nth(1).locator(".today-also")).toContainText("Nanoswarm");
  await page.goto("/?view=brief");
  await expect(page.locator(".brief-card")).toHaveCount(2);
  await expect(page.locator(".brief-also")).toContainText("Also from B Site");
  await expect(page.locator("#brief-map")).toHaveAttribute("data-markers", "1,2");
  await expect(page.locator(".brief-legend")).toContainText("1-2: cast from, numbered as in the list");
  const grouped = page.locator(".brief-card").filter({ has: page.locator(".brief-also") });
  const order = await grouped.locator("p").evaluateAll((nodes) => nodes.map((node) => node.className));
  expect(order.indexOf("brief-also")).toBeGreaterThan(2);
  expect(order.indexOf("brief-evidence")).toBeGreaterThan(order.indexOf("brief-also"));
  const directory = await mkdtemp(join(tmpdir(), "tested-reads-brief-"));
  try {
    const path = join(directory, "brief.pdf");
    const pdf = await page.pdf({ path, printBackground: true });
    expect((await stat(path)).size).toBe(pdf.length);
    expect(pdf.length).toBeGreaterThan(0);
    expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
  } finally {
    await rm(directory, { recursive: true });
  }
});

for (const width of [1280, 390]) {
  test(`NRG Ascent watch reference and map legend are readable at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/?team=nrg&map=ascent");
    await page.locator(".today-section .today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
    const row = page.locator(".today-section .watch-row").first();
    await expect(row.locator("..").locator(".watch-match-header")).toContainText(/vs .+ · .+ · \d{4}-\d{2}-\d{2}/);
    await expect(row.locator(".watch-row-main")).toContainText(/\w+ · Map \d+ · Round \d+/);
    await expect(row).toContainText(/cast \d+(?:\.\d+)? s before barriers drop/);
    await expect(row).toContainText(/round start \d{2}:\d{2} UTC/);
    await expect(page.getByLabel("Map legend")).toBeVisible();
    await expect(page.getByLabel("Map legend")).toContainText("A B C sites");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}

for (const width of [1280, 390]) {
  test(`default map legend is compact and readable at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    const legend = page.getByLabel("Map legend");
    const index = await (await page.request.get("/data/index.json")).json();
    const exported = await (await page.request.get(`/data/teams/${index.default.team}/${index.default.map}.json`)).json();
    await expect(legend.locator(".legend-title")).toHaveText(await page.locator(".today-section .today-line").first().innerText());
    expect(exported.today[0].spot).toBeTruthy();
    await expect(legend).toContainText("Cast from: where the player stood when casting");
    await expect(legend).not.toContainText("(when available)");
    await expect(legend).not.toContainText("Cast from: C Garage");
    await expect(legend).not.toContainText(`Cast from: ${exported.today[0].spot}`);
    await expect(legend).toContainText("heat: this player's early defence utility casts (cast positions)");
    await expect(legend.locator(".legend-step")).toHaveText(densityLegendLabels(densityThresholds(exported.today[0].layer.cells)));
    await expect(legend.locator(".legend-unit")).toHaveText("casts");
    await expect(legend).toContainText("A B C sites");
    expect(await legend.evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(await legend.evaluate((element) => element.clientWidth));
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.goto("/?team=flyquest-red&map=haven");
    await expect(legend.locator(".legend-title")).toHaveText("Turret cast from C Garage");
    await expect(legend).toContainText("Route in: most common attacker move into the spot");
    await expect(legend.locator(".legend-step")).toHaveText(["1", "2", "3", "4+"]);
  });
}

test("utility pointers avoid duplicate cards and select their map layer", async ({ page }) => {
  await page.goto("/?team=nrg&map=ascent");
  await expect(page.locator(".today-section .today-card")).toHaveCount(2);
  const firstItem = await page.locator(".today-section .today-card").first().getAttribute("data-item") ?? "";
  const secondItem = await page.locator(".today-section .today-card").nth(1).getAttribute("data-item") ?? "";
  const secondLayer = await page.locator(".today-section .today-card").nth(1).getAttribute("data-layer-name") ?? "";
  await page.goto("/?team=nrg&map=ascent&tab=utility");
  await expect(page.locator(".page-content .today-pointer")).toHaveCount(3);
  await expect(page.locator(".page-content .today-card")).toHaveCount(1);
  const groupedPointer = page.locator(".today-pointer").nth(1);
  await expect(groupedPointer).toHaveAttribute("data-item", firstItem);
  await groupedPointer.click();
  await expect(groupedPointer).toHaveClass(/selected/);
  const pointer = page.locator(".today-pointer").nth(2);
  await expect(pointer).toContainText("In Use today");
  await pointer.click();
  await expect(pointer).toHaveClass(/selected/);
  await expect(pointer).toHaveCSS("background-color", "rgb(33, 33, 37)");
  await expect(pointer).toHaveCSS("color", "rgb(244, 244, 246)");
  await expect(pointer).toHaveAttribute("data-item", secondItem);
  const selectedUrl = new URL(page.url());
  expect(selectedUrl.searchParams.get("item")).toBe(secondItem);
  selectedUrl.searchParams.set("view", "today");
  await page.goto(selectedUrl.toString());
  await expect(page.locator(".today-section .today-card").nth(1)).toHaveClass(/selected/);
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-layer", secondLayer);
  await expect(page.getByLabel("Map legend")).toContainText("early defence utility casts");
});

test("Use today rounds open inline and stay visible at 1280x720", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const sample = {
      feature: "a40",
      title: "Synthetic fake scouting card",
      headline: "Synthetic A Main setup",
      stat: "2/3 · league 1/3",
      line: "Synthetic aggregate detail",
      detail: "Fake-only detail for the browser test.",
      side: "their_defence",
      plan: "Fake-only suggestion.",
      use_today: true,
      matches_seen: 2,
      passes: true,
      validated: true,
      k: 2,
      n: 3,
      rate: 2 / 3,
      league_k: 1,
      league_n: 3,
      league_rate: 1 / 3,
      score: 1,
      watch: [{ event: "VCT Fake Event", date: "2026-01-01", map_number: 2, round_number: 14, t: 0 }],
      layer: {
        name: "Synthetic A Main layer",
        grid: 64,
        cells: [[1, 2, 1], [3, 4, 2], [5, 6, 3], [7, 8, 4], [9, 10, 5]],
        spot: { u: 0.3, v: 0.35, name: "Synthetic A Main spot" },
        site: "A",
      },
      site: "A",
    };
    data.team = "2GAME eSports";
    data.today = [
      { ...sample, feature: "f", title: "Synthetic fake weak spot", headline: "Their defence after losing the first duel", line: "2GAME eSports won 13/26 rounds.", detail: "2GAME eSports won 13/26 rounds.", side: "their_defence", layer: null },
      sample,
      { ...sample, feature: "c", title: "Synthetic fake utility", headline: "Synthetic B Main utility", layer: { ...sample.layer, spot: { u: 0.7, v: 0.65, name: "Synthetic B Main spot" }, site: "B" }, site: "B" },
    ];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  const { situations } = await page.evaluate(() => fetch("./data-fake/teams/fake-bravo/fakemapa.json").then((response) => response.json()));
  expect(formatScopePeriod(situations.scope)).toMatch(/^\d+ match(?:es)? · [A-Z][a-z]{2} \d{4}(?: – [A-Z][a-z]{2} \d{4})?$/);
  await expect(page.locator(".selection-period")).toHaveText(formatScopePeriod(situations.scope));

  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(3);
  await expect(cards.nth(1)).toContainText("2 of 3 rounds · 2 matches");
  await expect(page.locator(".legend-title")).toHaveText("Synthetic A Main layer");
  await expect(cards.nth(1)).toHaveClass(/selected/);
  await expect(cards.nth(1)).toHaveAttribute("data-layer-name", await page.locator(".legend-title").textContent() ?? "");
  await cards.nth(1).click();
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-layer", "Synthetic A Main layer");
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-ring", "Synthetic A Main spot");
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-render", "dots");
  await cards.nth(2).click();
  await expect(page.locator(".legend-title")).toHaveText("Synthetic B Main utility");
  await expect(page.locator(".legend-unit")).toHaveText("casts");
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-ring", "Synthetic B Main spot");
  await cards.nth(1).click();
  await expect(cards.nth(0)).not.toHaveClass(/selected/);
  await expect(page.locator(".legend-unit")).toHaveText("rounds");
  const todayText = await page.locator(".today-section").innerText();
  const textWithoutDate = todayText
    .replace(/Matches [A-Z][a-z]{2} \d{4}(?: – [A-Z][a-z]{2} \d{4})?/, "")
    .replace(/ · \d{4}-\d{2}-\d{2}/g, "");
  expect(textWithoutDate).not.toMatch(/(?<![A-Za-z0-9_])\d{4,}(?![A-Za-z0-9_])/);
  for (const card of await cards.all()) await expect(card).not.toContainText("league 0%");
  await expect(page.locator('.today-card[data-feature="habit"]')).toHaveCount(0);
  const otherCardHeights = await Promise.all([
    cards.nth(1).evaluate((card) => card.getBoundingClientRect().height),
    cards.nth(2).evaluate((card) => card.getBoundingClientRect().height),
  ]);
  const firstCard = cards.first();
  await firstCard.click();
  await expect(page.locator(".legend-title")).toHaveText("All player positions");
  await expect(firstCard).not.toHaveClass(/selected/);
  await expect(cards.nth(1)).not.toHaveClass(/selected/);
  await firstCard.getByRole("button", { name: "Rounds to watch" }).click();

  const panel = page.locator(".today-section > .watch-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("button", { name: "Close" })).toBeVisible();
  const rows = panel.locator(".watch-row");
  expect(await rows.count()).toBeGreaterThan(0);
  expect(await rows.count()).toBeLessThanOrEqual(12);
  const firstRow = rows.first();
  await expect(firstRow).toBeVisible();
  await expect(firstRow.locator(".watch-row-main")).toHaveText("Map 2 · Round 14 · opening duel 0 s after barriers drop");
  await expect(panel.locator(".watch-match-header")).toContainText([/VCT Fake Event · 2026-01-01/]);
  await expect(firstRow.locator(".watch-row-note")).toHaveCount(0);
  const bounds = await firstRow.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.y).toBeGreaterThanOrEqual(0);
  expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(720);
  await expect(firstRow).toBeInViewport();
  expect(await cards.nth(1).evaluate((card) => card.getBoundingClientRect().height)).toBe(otherCardHeights[0]);
  expect(await cards.nth(2).evaluate((card) => card.getBoundingClientRect().height)).toBe(otherCardHeights[1]);

  await panel.getByRole("button", { name: "Close" }).click();
  await expect(panel).toHaveCount(0);
});

test("map shows all player positions when Use today has no layered items", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const layeredItem = {
      feature: "a40", title: "Synthetic tab layer", headline: "Synthetic tab layer", line: "Fake aggregate",
      detail: "Fake aggregate", stat: "2/3", side: "their_defence", plan: "Fake suggestion", use_today: false,
      matches_seen: 2, passes: true, validated: true, k: 2, n: 3, rate: 2 / 3,
      league_k: 1, league_n: 3, league_rate: 1 / 3, score: 1, watch: [],
      layer: { name: "Synthetic tab layer", grid: 64, cells: [[1, 2, 1]], spot: null, site: null },
    };
    data.today = [{ ...layeredItem, feature: "f", title: "Synthetic weak spot", headline: "Their defence weak spot", use_today: true, layer: null }];
    data.attack_plan = [layeredItem];
    await route.fulfill({ response, json: data });
  });

  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.locator(".legend-title")).toHaveText("All player positions");
  await expect(page.locator(".today-card.selected")).toHaveCount(0);
  await page.locator(".today-section .today-card").click();
  await expect(page.locator(".today-card.selected")).toHaveCount(0);
  await expect(page.locator(".legend-title")).toHaveText("All player positions");
});

test("Use today is hidden when a fake team-map has no items", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  let empty = false;
  await page.route("**/data-fake/teams/fake-alpha/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.habits = [];
    data.players = [];
    data.today = empty ? [] : [{
      feature: "a40", title: "Synthetic fake item", headline: "Synthetic fake item", line: "Fake aggregate",
      stat: "1/2", side: "their_defence", plan: "Fake suggestion", use_today: true, matches_seen: 1,
      k: 1, n: 2, rate: 0.5, league_k: 1, league_n: 3, league_rate: 1 / 3,
      score: 1, watch: [],
    }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-alpha");
  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(1);
  await expect(page.locator("#today-title")).toHaveText("Use today");

  empty = true;
  await page.goto("/?data=fake&team=fake-alpha");
  await expect(page.locator(".today-section")).toHaveCount(0);
  await expect(page.locator(".today-card")).toHaveCount(0);
  await expect(page.getByText(/No supported pattern|No recommendations/i)).toHaveCount(0);
  const data = await page.evaluate(() => fetch("./data-fake/teams/fake-alpha/fakemapa.json").then((response) => response.json()));
  const index = await page.evaluate(() => fetch("./data-fake/index.json").then((response) => response.json()));
  const team = [...index.groups.vct, ...index.groups.gc].find((entry) => entry.slug === "fake-alpha");
  await expect(page.locator(".side-nav-item")).toHaveCount(2 + Number(Boolean(data.operator?.main_holder)) + Number(Boolean(data.situations?.cells?.length)) + Number(Boolean(team.maps.length)));
  await expect(page.locator('.side-nav-item[data-view="players"]')).toBeVisible();
});

test("the fake index default drives selection and user-facing labels", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const alpha = data.groups.vct.find((entry: { slug: string }) => entry.slug === "fake-alpha");
    alpha.team = "1234";
    data.default = { team: alpha.slug, map: alpha.maps[0].map };
    data.cloud9_opponents = ["fake-bravo", "fake-alpha"];
    data.coverage = {
      vct: { events: ["VCT Fake Kickoff", "Masters Fake"], series: 14, rounds: 302, first_match_date: "2025-01-01", last_match_date: "2025-08-31" },
      gc: { events: ["Game Changers Fake"], series: 3, rounds: 76, first_match_date: "2025-02-01", last_match_date: "2025-02-01" },
    };
    data.headline = {
      vct: { model_rate: 0.6, league_rate: 0.4, difference: 0.2, difference_interval: [0.05, 0.35], n: 4038 },
      gc: { model_rate: 0.7, league_rate: 0.5, difference: 0.2, difference_interval: [0.1, 0.3], n: 76 },
    };
    data.public_card_test = {
      vct: { cards: 12, selected_cards: 15, excluded_no_casts: 3, rounds: 31, hit_rate: 0.6, baseline_rate: 0.4, difference: 0.2, difference_interval: [0.05, 0.3],
        use_today: { cards: 8, selected_cards: 10, excluded_no_casts: 2, rounds: 20, hit_rate: 0.65, baseline_rate: 0.35, difference: 0.3, difference_interval: [0.1, 0.4] } },
      gc: { cards: 6, selected_cards: 9, excluded_no_casts: 3, rounds: 18, hit_rate: 0.7, baseline_rate: 0.5, difference: 0.2, difference_interval: [0.1, 0.3],
        use_today: { cards: 4, selected_cards: 7, excluded_no_casts: 3, rounds: 12, hit_rate: 0.75, baseline_rate: 0.45, difference: 0.3, difference_interval: [0.15, 0.45] } },
    };
    data.team_specific_headline = { vct: true, gc: true };
    data.team_specific_other_history_mean_rate = { vct: 0.3, gc: 0.4 };
    data.method = "Each utility read is built from earlier matches and tested on the team's latest match against a league baseline from matches before it.";
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/teams/fake-alpha/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.data_period = { start: "2025-01-01", end: "2025-08-31" };
    Object.assign(data.situations.scope, { matches: 14, start: "2025-01-01", end: "2025-08-31" });
    data.attack_plan = [];
    data.utility = [];
    data.weak_spots = [{ feature: "f", title: "Synthetic weakness", headline: "Synthetic weakness", line: "Aggregate", stat: "8/12", k: 8, n: 12, league_rate: 0.4, plan: "Fake plan", watch: [], layer: null }];
    data.habits = [];
    data.players = [];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake");

  const index = await page.evaluate(async () => fetch("./data-fake/index.json").then((response) => response.json()));
  const teamSelect = page.locator('select[name="team"]');
  const mapSelect = page.locator('select[name="map"]');
  await expect(teamSelect).toHaveValue(index.default.team);
  await expect(mapSelect).toHaveValue(index.default.map);
  await expect(teamSelect.locator("optgroup").nth(0)).toHaveAttribute("label", "Cloud9's opponents");
  await expect(teamSelect.locator("optgroup").nth(0).locator("option")).toHaveText(["Fake Bravo", "Team 1234"]);
  await expect(teamSelect.locator("optgroup").nth(1)).toHaveAttribute("label", "VCT");
  await expect(teamSelect.locator("optgroup").nth(2)).toHaveAttribute("label", "Game Changers");
  await expect(page.locator(".selection-period")).toHaveText("14 matches · Jan 2025 – Aug 2025");
  const data = await page.evaluate(() => fetch("./data-fake/teams/fake-alpha/fakemapa.json").then((response) => response.json()));
  const team = [...index.groups.vct, ...index.groups.gc].find((entry) => entry.slug === index.default.team);
  await expect(page.locator(".side-nav-item")).toHaveCount(3 + Number(Boolean(data.operator?.main_holder)) + Number(Boolean(data.situations?.cells?.length)) + Number(Boolean(team.maps.length)));
  await expect(page.locator('.side-nav-item[data-view="players"]')).toBeVisible();
  await expect(page.locator('.side-nav-item[data-view="habits"]')).toHaveAttribute("aria-current", "page");
  await expect(page).toHaveURL(/view=habits/);

  await page.getByRole("button", { name: "About the numbers" }).click();
  const dialog = page.locator("#about-dialog");
  await expect(dialog.locator(".event-coverage")).toHaveText([
    "VCT: Events VCT Fake Kickoff and Masters Fake · 14 series · 302 rounds · Match dates 2025-01-01 to 2025-08-31",
    "Game Changers: Events Game Changers Fake · 3 series · 76 rounds · Match dates 2025-02-01",
  ]);
  const expectedPp = (value: number) => `${value > 0 ? "+" : ""}${(value * 100).toFixed(1)} pp`;
  const expectedHeadline = `Utility reads from earlier matches held in each team's latest match more often than a league baseline: ${expectedPp(index.headline.vct.difference)} in VCT (95% CI ${expectedPp(index.headline.vct.difference_interval[0])} to ${expectedPp(index.headline.vct.difference_interval[1])}), ${expectedPp(index.headline.gc.difference)} in Game Changers (95% CI ${expectedPp(index.headline.gc.difference_interval[0])} to ${expectedPp(index.headline.gc.difference_interval[1])}).`;
  await expect(dialog.locator("section").filter({ hasText: "Headline result" })).toContainText(expectedHeadline);
  expect(await dialog.locator(".headline-result").first().locator("..").evaluate((node) => node.textContent)).toBe(expectedHeadline);
  await expect(dialog.locator(".headline-context")).toHaveText([/in VCT \(95% CI .+\),$/, /in Game Changers \(95% CI .+\)\.$/]);
  await expect(dialog).toContainText("They are specific to the team: with another team's history in place of theirs");
  await expect(dialog).toContainText(index.method);
  await expect(dialog).toContainText("12 of 15 selected cards had an eligible cast in the latest match");
  await expect(dialog).toContainText("6 of 9 selected cards had an eligible cast in the latest match");
  await expect(dialog).toContainText("Match test of the Use today reads (picked from earlier matches, scored in each team's latest match): VCT: 65.0% versus 35.0% league baseline, +30.0 pp (95% CI +10.0 pp to +40.0 pp); 8 of 10 Use today cards had an eligible cast in the latest match; Game Changers: 75.0% versus 45.0% league baseline, +30.0 pp (95% CI +15.0 pp to +45.0 pp); 4 of 7 Use today cards had an eligible cast in the latest match.");
  await expect(dialog).toContainText("How to read a card");
  await expect(dialog).toContainText("valorant-api.com");
  await expect(dialog).toContainText("This project isn't endorsed by Riot Games");
  await expect(dialog.locator("table")).toHaveCount(0);
  const dialogText = (await dialog.innerText()).toLowerCase();
  for (const forbidden of ["descriptive", "also common", "look like the league", "not validated", "not passed", "not built", "placebo", "not enough rounds"]) {
    expect(dialogText).not.toContain(forbidden);
  }
  await expect(dialog).not.toContainText("map cells");
  const bareNumbers = await page.locator("#app *").evaluateAll((elements) =>
    elements.filter((element) => element.children.length === 0 && /^\d{4,}$/.test(element.textContent?.trim() ?? ""))
      .map((element) => element.textContent?.trim()),
  );
  expect(bareNumbers).toEqual([]);
  await expect(teamSelect.locator("option").filter({ hasText: /^\d+$/ })).toHaveCount(0);
});

test("Use today stays populated for ten shuffled fake team-maps", async ({ page }) => {
  const groups = {
    vct: Array.from({ length: 5 }, (_value, index) => ({
      team: `Synthetic VCT ${index}`,
      slug: `synthetic-vct-${index}`,
      maps: [{ map: `synthetic-map-${index}`, def_rounds: 12 }],
    })),
    gc: Array.from({ length: 5 }, (_value, index) => ({
      team: `Synthetic GC ${index}`,
      slug: `synthetic-gc-${index}`,
      maps: [{ map: `synthetic-gc-map-${index}`, def_rounds: 12 }],
    })),
  };
  const fakeIndex = {
    generated_at: "2026-01-01T00:00:00Z",
    groups,
    coverage: {
      vct: { events: ["Synthetic VCT"], series: 5, rounds: 60, first_match_date: "2026-01-01", last_match_date: "2026-01-01" },
      gc: { events: ["Synthetic GC"], series: 5, rounds: 60, first_match_date: "2026-01-01", last_match_date: "2026-01-01" },
    },
    headline: {
      vct: { model_rate: null, league_rate: null, difference: null, difference_interval: [null, null], n: 0 },
      gc: { model_rate: null, league_rate: null, difference: null, difference_interval: [null, null], n: 0 },
    },
    team_specific_headline: { vct: false, gc: false },
    team_specific_other_history_mean_rate: { vct: null, gc: null },
    method: "Synthetic method line.",
    default: { team: groups.vct[0].slug, map: groups.vct[0].maps[0].map },
    cloud9_opponents: [],
  };
  const teams = [...groups.vct, ...groups.gc];
  await page.route("**/data-fake/index.json", (route) => route.fulfill({ json: fakeIndex }));
  await page.route("**/data-fake/maps/*.json", (route) => {
    const map = new URL(route.request().url()).pathname.split("/").at(-1)?.replace(/\.json$/, "") ?? "fake-map";
    return route.fulfill({ json: { map, grid: 10, cells: [], sites: [], zones: [], callouts: [] } });
  });
  await page.route("**/data-fake/teams/**", (route) => {
    const parts = new URL(route.request().url()).pathname.split("/");
    const slug = parts.at(-2) ?? "";
    const map = parts.at(-1)?.replace(/\.json$/, "") ?? "";
    const team = teams.find((entry) => entry.slug === slug);
    return route.fulfill({
      json: {
        team: team?.team ?? "Synthetic team",
        map,
        group: team?.slug.startsWith("synthetic-gc") ? "gc" : "vct",
        def_rounds: 12,
        data_period: { start: "2026-01-01", end: "2026-01-01" },
        today: [],
        attack_plan: [],
        utility: [],
        weak_spots: [],
        habits: [],
        players: [],
      },
    });
  });

  const shuffled = [...teams];
  for (let index = shuffled.length - 1; index > 0; index -= 1) {
    const swap = Math.floor(Math.random() * (index + 1));
    [shuffled[index], shuffled[swap]] = [shuffled[swap], shuffled[index]];
  }
  for (const team of shuffled) {
    const map = team.maps[0].map;
    await page.goto(`/?data=fake&team=${team.slug}&map=${map}`);
    await expect(page.locator(".today-section")).toHaveCount(0);
    await expect(page.locator(".today-card")).toHaveCount(0);
    await expect(page.locator(".tab-button")).toHaveCount(0);
    await expect(page.getByText(/No supported pattern|No recommendations/i)).toHaveCount(0);
  }
});

test("Use today separates other-map standouts and prefixes their map", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.situations = { dims: [], fields: [], sites: [], cells: [], ...data.situations, scope: { matches: 3, start: null, end: null, defence: 0, attack: 0 } };
    const item = {
      feature: "a40", title: "Synthetic scope card", headline: "Synthetic scope headline", line: "Fake aggregate",
      stat: "2/3", plan: "Fake plan", use_today: true, matches_seen: 2,
      passes: true, validated: true, k: 2, n: 3, rate: 2 / 3, league_k: 1, league_n: 3,
      league_rate: 1 / 3, score: 1, watch: [], layer: null,
    };
    data.today = [
      { ...item, title: "On-map utility", headline: "On-map utility by 0:20", scope: "on_map" },
      { ...item, title: "Other-map utility", headline: "Recon Bolt by 0:20", scope: "other_map", map: "Breeze" },
    ];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");

  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(2);
  await expect(cards.nth(0)).toContainText("On-map utility by 0:20");
  await expect(cards.nth(1)).toContainText("Breeze · Recon Bolt by 0:20");
  await expect(cards.nth(0).locator(".metric-group").last()).toHaveText("2 of 3 matches");
  await expect(cards.nth(1).locator(".metric-group").last()).toHaveText("2 matches on Breeze");
  await expect(page.locator(".other-maps-heading")).toHaveText("From their other maps");
  const startsOtherMapSection = await page.locator(".other-map-grid").evaluate((grid) => grid.previousElementSibling?.classList.contains("other-maps-heading"));
  expect(startsOtherMapSection).toBe(true);
  const cardText = (await page.locator(".today-section").innerText()).toLowerCase();
  for (const forbidden of ["also common", "descriptive", "not validated", "not passed", "not built", "placebo"]) {
    expect(cardText).not.toContain(forbidden);
  }
  await page.goto("/?data=fake&team=fake-bravo&view=brief");
  await expect(page.locator(".brief-card").nth(0).locator(".brief-count")).toContainText("2 of 3 matches");
  await expect(page.locator(".brief-card").nth(1).locator(".brief-count")).toContainText("2 matches on Breeze");
  await expect(page.locator(".brief-card").nth(1).locator(".brief-count-group").last()).toHaveText("2 matches on Breeze");
});

test("self-scout uses private-team copy and labels the block", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.self_scout = true;
    data.today = [{
      feature: "a40", title: "Synthetic public headline", headline: "Synthetic public headline",
      self_headline: "Synthetic self headline", self_plan: "Synthetic self plan", line: "Fake aggregate",
      stat: "2/3", plan: "Not the self plan", use_today: true, matches_seen: 2,
      passes: true, validated: true, k: 2, n: 3, rate: 2 / 3, league_k: 1, league_n: 3,
      league_rate: 1 / 3, score: 1, watch: [], layer: null,
    }, {
      feature: "c", kind: "utility", title: "Synthetic utility", headline: "Synthetic utility",
      self_headline: "Your fake utility", self_plan: "Vary where you set your Trapwire around A Main.",
      line: "Fake aggregate", stat: "2/3", plan: "Check A Main for Trapwire before you commit there.",
      use_today: true, passes: true, validated: true, k: 2, n: 3, rate: 2 / 3,
      league_k: 1, league_n: 3, league_rate: 1 / 3, score: 0.5, watch: [], layer: null,
    }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.getByRole("heading", { name: "What opponents can read about you" })).toBeVisible();
  await expect(page.locator(".self-scout-tag")).toHaveText("Self-scout");
  await expect(page.locator(".today-card").first()).toContainText("Synthetic self headline");
  await expect(page.locator(".today-card").first()).toContainText("Synthetic self plan");
  await expect(page.locator(".today-card").first()).not.toContainText("Synthetic public headline");
  await expect(page.locator(".today-card").nth(1)).toContainText("Vary where you set your Trapwire around A Main.");
  await expect(page.locator(".today-card").nth(1)).not.toContainText("Check A Main for Trapwire before you commit there.");
});

test("default two-read brief fits one landscape page", async ({ page }) => {
  await page.goto("/?view=brief&team=flyquest-red&map=haven");
  await expect(page.locator(".brief-card")).toHaveCount(2);
  await page.emulateMedia({ media: "print" });
  await expect(page.locator(".brief-rate")).toHaveCount(2);
  for (const number of await page.locator(".brief-rate").all()) expect(parseFloat(await number.evaluate((element) => getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(34 * 96 / 72);
  for (const meta of await page.locator(".brief-count, .brief-evidence, .brief-legend, .brief-notice").all()) expect(parseFloat(await meta.evaluate((element) => getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(8.5 * 96 / 72 - 0.01);
  for (const size of ["letter", "a4"]) {
    await page.addStyleTag({ content: `@page { size: ${size} landscape; }` });
    const pdf = await page.pdf({ printBackground: true, preferCSSPageSize: true });
    expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
  }
});

test("Brief opens a printable PDF with eligible standout cards", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.context().addInitScript(() => {
    window.print = () => { document.documentElement.dataset.printCalled = "true"; };
  });
  await page.context().route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.data_period = { start: "2026-01-01", end: "2026-02-01" };
    await route.fulfill({ response, json: data });
  });
  await page.context().route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.data_period = { start: "2025-01-16", end: "2025-08-31" };
    Object.assign(data.situations.scope, { matches: 7, start: "2025-01-16", end: "2025-08-31" });
    const top = {
      feature: "a40", title: "Synthetic brief top", headline: "Synthetic brief headline", line: "Fake aggregate",
      stat: "6/8 · league 4/8", plan: "Check A Main for Trapwire before you commit there.", use_today: true, matches_seen: 4,
      passes: true, validated: true, k: 6, n: 8, rate: 0.75, league_k: 4, league_n: 8,
      league_rate: 1 / 3, score: 4, watch: [
        { opponent: "Fake Opponent", event: "Fake Event", date: "2026-01-01", map_number: 2, round_number: 14 },
        { opponent: "Fake Other", event: "Fake Stage", date: "2026-01-02", map_number: 1, round_number: 5 },
      ], scope: "on_map",
      layer: { name: "Synthetic brief layer", grid: 10, cells: [[1, 2, 1]], spot: null, site: null },
    };
    const otherMap = { ...top, title: "Synthetic brief other map", headline: "Synthetic brief other map", scope: "other_map", map: "Sunset", layer: null, plan: "Synthetic other-map plan" };
    data.attack_plan = [top];
    data.today = [top, otherMap];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");
  const [brief] = await Promise.all([
    page.waitForEvent("popup"),
    page.getByRole("button", { name: "Brief (PDF)" }).click(),
  ]);

  await expect(brief).toHaveURL(/view=brief&team=fake-bravo&map=fakemapa&data=fake/);
  await expect(brief.getByRole("heading", { name: "Synthetic brief headline" })).toBeVisible();
  await expect(brief.locator(".brief-header")).toContainText("7 matches · Jan 2025 – Aug 2025");
  await expect(brief.locator(".brief-card")).toHaveCount(2);
  await expect(brief.locator(".brief-card").first().locator(".brief-stat")).toContainText("6 of 8 rounds · 4 of 7 matches");
  await expect(brief.locator(".brief-card").first()).toContainText("Check A Main for Trapwire before you commit there.");
  await expect(brief.locator(".brief-card").first().locator(".brief-evidence")).toContainText("vs Fake Opponent · Fake Event · Map 2 · Round 14");
  await expect(brief.locator(".brief-card").first().locator(".brief-evidence")).toContainText("vs Fake Other · Fake Stage · Map 1 · Round 5");
  await expect(brief.locator(".brief-map")).toContainText("Selected position");
  await expect(brief.locator(".brief-card").nth(1).locator("h3")).toHaveText("Sunset · Synthetic brief other map");
  await expect(brief.locator(".brief-map .legend-title")).toHaveText("Synthetic brief layer");
  await expect(brief.locator(".brief-notice")).toContainText("Official GRID esports data");
  await expect(brief.locator(".brief-notice")).toContainText("aggregates");
  await expect(brief.locator(".brief-notice")).not.toContainText("Raw data is not included");
  await expect(brief.locator(".brand-mark")).toHaveCount(0);
  await brief.getByRole("button", { name: "Print" }).click();
  await expect(brief.locator("html")).toHaveAttribute("data-print-called", "true");
  const pdf = await brief.pdf({ printBackground: true });
  expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
});

test("utility brief explains that the marker is the player's cast position", async ({ page }) => {
  await page.goto("/?view=brief");
  await expect(page.locator(".brief-map")).toContainText("Cast from: where the player stood when casting");
});

test("About the numbers omits validation tables and removed status labels", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.coverage = {
      vct: { events: ["Synthetic VCT"], series: 2, rounds: 20, first_match_date: "2025-01-01", last_match_date: "2025-08-31" },
      gc: { events: ["Synthetic GC"], series: 1, rounds: 10, first_match_date: "2025-02-01", last_match_date: "2025-02-01" },
    };
    data.headline = {
      vct: { model_rate: 0.6, league_rate: 0.4, difference: 0.2, difference_interval: [0.05, 0.35], n: 20 },
      gc: { model_rate: 0.7, league_rate: 0.5, difference: 0.2, difference_interval: [0.1, 0.3], n: 10 },
    };
    data.team_specific_headline = { vct: true, gc: false };
    data.team_specific_other_history_mean_rate = { vct: 0.3, gc: 0.4 };
    data.method = "Each utility read is built from earlier matches and tested on the team's latest match against a league baseline from matches before it.";
    data.public_card_test = { vct: { cards: 9, rounds: 41, hit_rate: null, baseline_rate: null,
      difference: null, difference_interval: [null, null], use_today: {
      cards: 7, rounds: 31, hit_rate: null, baseline_rate: null, difference: null, difference_interval: [null, null],
      team_maps: 11, use_today_reads: 15, card_rounds: 31, unique_rounds: 22, matches: 4,
      use_today_by_kind: { utility_on_map: 10, utility_other_map: 2, attack_plan: 1, weak_spot: 1, other: 1 },
    } } };
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-alpha");
  await page.getByRole("button", { name: "About the numbers" }).click();

  const dialog = page.locator("#about-dialog");
  await expect(dialog.getByRole("heading", { name: "Data" })).toBeVisible();
  await expect(dialog).toContainText("VCT: Events Synthetic VCT · 2 series · 20 rounds · Match dates 2025-01-01 to 2025-08-31");
  await expect(dialog).toContainText("Headline result");
  await expect(dialog).toContainText("+20.0 pp in VCT (95% CI +5.0 pp to +35.0 pp)");
  await expect(dialog).toContainText("+20.0 pp in Game Changers (95% CI +10.0 pp to +30.0 pp)");
  await expect(dialog).not.toContainText("They are specific to the team");
  await expect(dialog).toContainText("How to read a card");
  await expect(dialog).toContainText("7 of 10 Use today utility reads on the map had a cast in the held-out match");
  await expect(dialog).toContainText("The card test scores Use today reads on the selected map");
  await expect(dialog).toContainText("Each denominator counts the eligible rounds described on that card.");
  await expect(dialog).toContainText("Cast from means where the player stood when casting.");
  await expect(dialog).toContainText("aggregates");
  await expect(dialog).not.toContainText("Raw data is not included");
  for (const phrase of ["counted, not scored", "on another map", "attack plan", "weak spot"]) await expect(dialog).not.toContainText(phrase);
  await expect(dialog).toContainText("31 card-rounds over 22 distinct rounds in 4 matches");
  await expect(dialog.locator("table")).toHaveCount(0);
  await expect(dialog.locator(".validation-table, .team-specific-table, .not-built")).toHaveCount(0);
  const dialogText = (await dialog.innerText()).toLowerCase();
  for (const forbidden of ["descriptive", "also common", "look like the league", "not validated", "not passed", "not built", "placebo", "not enough rounds"]) {
    expect(dialogText).not.toContain(forbidden);
  }
});

test("map legend names all player positions when no item is selected", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [];
    data.attack_plan = [];
    data.utility = [];
    data.weak_spots = [];
    data.habits = [];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.locator(".legend-title")).toHaveText("All player positions");
});

test("Attack plan page displays its items without a separate summary card", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const sample = {
      feature: "a40", title: "Synthetic top", headline: "Synthetic top passing item", line: "Fake aggregate",
      stat: "8/12 · league 4/12", side: "their_defence", plan: "Fake suggestion", use_today: false,
      matches_seen: 4, passes: true, validated: true, k: 8, n: 12, rate: 2 / 3,
      league_k: 4, league_n: 12, league_rate: 1 / 3, score: 1, watch: [],
    };
    data.today = [];
    data.attack_plan = [sample, { ...sample, title: "Synthetic second", headline: "Synthetic second passing item", stat: "8/12 · league 5/12" }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=attack_plan");

  const cards = page.locator('.page-content .today-card[data-card-location="list"]');
  await expect(cards).toHaveCount(2);
  await expect(cards.nth(0)).toContainText("Synthetic top passing item");
  await expect(cards.nth(0)).toContainText("8 of 12 rounds · 4 matches");
  await expect(cards.nth(0).locator(".today-metric strong")).toHaveText("67% Habit rate vs league 33%");
  await expect(cards.nth(1)).toContainText("Synthetic second passing item");
  await expect(page.locator(".conclusion, .conclusion-primary")).toHaveCount(0);
  await expect(page.locator(".side-nav small")).toHaveText("main holder");
  await expect(page.locator('.side-nav-item[data-view="attack"] strong')).toHaveText("2");
  await expect(page.getByRole("heading", { name: "Attack plan" })).toBeVisible();
});

test("Attack plan pointers select the Use today map layer and hidden reads leave the count", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const shared = {
      feature: "a40", title: "Synthetic shared attack", headline: "Synthetic shared attack", line: "Fake aggregate",
      side: "their_defence", plan: "Fake action", use_today: true, passes: true, validated: true,
      k: 8, n: 10, rate: 0.8, league_k: 2, league_n: 10, league_rate: 0.2, score: 2, watch: [],
      layer: { name: "Synthetic attack layer", grid: 64, cells: [], spot: null, site: null },
    };
    data.today = [shared];
    data.attack_plan = [shared, { ...shared, title: "Synthetic list attack", headline: "Synthetic list attack", use_today: false, score: 1 }];
    data.utility = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  const todayKey = await page.locator('.today-card[data-card-location="today"]').getAttribute("data-item");
  await page.locator('.side-nav-item[data-view="attack"]').click();
  await expect(page).toHaveURL(/view=attack/);
  await expect(page.locator('.side-nav-item[data-view="attack"] strong')).toHaveText("2");
  await expect(page.locator(".page-content .today-pointer")).toHaveCount(1);
  await expect(page.locator('.page-content .today-card[data-card-location="list"]')).toHaveCount(1);
  await expect(page.locator(".page-content .today-pointer")).toHaveAttribute("data-item", todayKey!);
  await page.locator(".page-content .today-pointer").click();
  await expect(page.locator(".page-content .today-pointer")).toHaveClass(/selected/);
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-layer", "Synthetic attack layer");
  const listCard = page.locator('.page-content .today-card[data-card-location="list"]');
  await listCard.locator('[data-action="coach-toggle"]').click();
  await listCard.getByRole("button", { name: "Hide", exact: true }).click();
  await expect(page.locator('.side-nav-item[data-view="attack"] strong')).toHaveText("1");
  await expect(page.locator('.page-content .today-card[data-card-location="list"]')).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.side-nav-item[data-view="attack"] strong')).toHaveText("1");
  await expect(page.locator(".page-content .today-pointer")).toHaveCount(1);
  await page.locator('.side-nav-item[data-view="today"]').click();
  const todayCard = page.locator('.today-card[data-card-location="today"]');
  await todayCard.locator('[data-action="coach-toggle"]').click();
  await todayCard.getByRole("button", { name: "Hide", exact: true }).click();
  await expect(page.locator('.side-nav-item[data-view="attack"]')).toHaveCount(0);
  await expect(page.locator('.side-nav-item[data-view="today"]')).toHaveAttribute("aria-current", "page");
});

test("empty pages are hidden and default selection is the first non-empty page", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const utility = { feature: "c", kind: "utility", title: "Synthetic utility", headline: "Synthetic utility read", line: "Aggregate detail", detail: "Aggregate detail", stat: "8/12 · league 4/12", plan: "Fake plan", k: 8, n: 12, rate: 2 / 3, league_rate: 1 / 3, watch: [], layer: null };
    const weakSpot = { ...utility, feature: "f", kind: "weak_spot", title: "Synthetic weak spot", headline: "Synthetic weak spot" };
    data.today = [];
    data.attack_plan = [];
    data.utility = [utility];
    data.weak_spots = [weakSpot];
    data.habits = [];
    data.players = [];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=attack_plan");

  await expect(page.locator(".today-section")).toHaveCount(0);
  const data = await page.evaluate(() => fetch("./data-fake/teams/fake-bravo/fakemapa.json").then((response) => response.json()));
  const index = await page.evaluate(() => fetch("./data-fake/index.json").then((response) => response.json()));
  const team = [...index.groups.vct, ...index.groups.gc].find((entry) => entry.slug === "fake-bravo");
  await expect(page.locator(".side-nav-item")).toHaveCount(4 + Number(Boolean(data.operator?.main_holder)) + Number(Boolean(data.situations?.cells?.length)) + Number(Boolean(team.maps.length)));
  await expect(page.locator('.side-nav-item[data-view="players"]')).toBeVisible();
  await expect(page.locator('.side-nav-item[data-view="attack"]')).toHaveCount(0);
  await expect(page.locator('.side-nav-item[data-view="utility"]')).toHaveAttribute("aria-current", "page");
  await expect(page).toHaveURL(/view=utility/);
  await expect(page.locator(".page-content .today-card")).toHaveCount(1);
  await expect(page.locator(".page-content")).toContainText("Synthetic utility read");
  await page.getByRole("button", { name: "Habits", exact: true }).click();
  await expect(page.locator(".page-content")).toContainText("Synthetic weak spot");
  await expect(page.locator(".conclusion, .today-empty-card")).toHaveCount(0);
});

test("Operator view shows holders, timed layers, and its descriptive note", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await expect(page.locator('.side-nav-item[data-view="habits"]')).toHaveAttribute("aria-current", "page");
  await page.getByRole("button", { name: /^Operator, \d+% main holder$/ }).click();
  expect(pageErrors).toEqual([]);
  await expect(page.locator('.side-nav-item[data-view="operator"]')).toHaveAttribute("aria-current", "page");

  await expect(page.locator(".operator-summary .method-note")).toHaveText(
    "Holder: player with an Operator at the end of the buy phase. Position and forward counts use Operator defence rounds where the holder was alive at the sample time; samples are 10 or 15 s and 30 s after barriers drop.",
  );
  await expect(page.getByRole("button", { name: "Show 0–20 s holder layer" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show 20–40 s holder layer" })).toBeVisible();
  await expect(page.locator(".operator-window-grid section h4")).toHaveText(["0–20 s", "20–40 s"]);
  await expect(page.locator(".operator-summary")).toContainText("Operator in 30 of 90 defence rounds");
  await expect(page.locator(".operator-summary")).toContainText("Main holder Player09 (Sova) 9/30 rounds · someone else 21/30");
  await expect(page.locator(".operator-summary h4").filter({ hasText: "Holders" }).locator("+ ul")).toContainText(
    "Player09 · Sova · 9/30 Operator rounds",
  );
  await expect(page.locator('.operator-holders .agent-badge[data-monogram="SV"]')).toBeVisible();
  const spot = page.locator(".operator-window-grid section").first().locator("li").first();
  const forward = page.locator(".operator-summary > ul").nth(1).locator("li").first();
  const spotCount = (await spot.textContent())?.match(/(\d+)\/(\d+)/);
  const forwardCount = (await forward.textContent())?.match(/(\d+)\/(\d+)/);
  expect(spotCount?.[2]).toBe("22");
  expect(forwardCount?.[2]).toBe(spotCount?.[2]);
  const operatorText = (await page.locator(".operator-summary").innerText()).toLowerCase();
  for (const forbidden of ["descriptive", "not validated", "placebo", "not enough rounds"]) {
    expect(operatorText).not.toContain(forbidden);
  }
});

test("Operator all-map fallback is labeled", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const allMaps = structuredClone(data.operator);
    data.operator = { ...data.operator, fallback: "all_maps", all_maps: allMaps };
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await page.getByRole("button", { name: /^Operator, \d+% main holder$/ }).click();
  await expect(page.locator('.side-nav-item[data-view="operator"]')).toHaveAttribute("aria-current", "page");

  await expect(page.locator(".operator-summary h3")).toContainText("All maps");
});

test("the 1280px scouting layout has no horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await page.getByRole("button", { name: /^Operator, \d+% main holder$/ }).click();
  const widths = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
  }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.body).toBeLessThanOrEqual(widths.viewport);
});

test("player cards show only measured entries with at least eight rounds", async ({ page }) => {
  await page.goto("/?data=fake&team=fake-alpha&tab=habits");
  const rows = page.locator(".habit-row");
  const cards = page.locator(".player-card");
  await expect(cards.first()).toBeVisible();
  const count = await cards.count();
  expect(count).toBeGreaterThan(0);
  expect(count).toBeLessThanOrEqual(5);
  for (let index = 0; index < count; index += 1) {
    const text = (await cards.nth(index).innerText()) ?? "";
    const match = text.match(/(\d+)\/(\d+)/);
    expect(match).not.toBeNull();
    expect(Number(match?.[2])).toBeGreaterThanOrEqual(8);
  }
  await expect(page.locator(".player-cards")).not.toContainText("Not enough rounds");
  await expect(rows.first()).toBeVisible();
});

test("default page separates recommendation grids and formats About coverage", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const indexResponse = await page.request.get("/data/index.json");
  const index = await indexResponse.json();
  const defaultTeam = [...index.groups.vct, ...index.groups.gc].find(
    (team) => team.slug === index.default.team,
  );
  expect(defaultTeam).toBeDefined();
  const defaultMap = index.default.map.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter: string) => letter.toUpperCase());
  await page.goto("/");
  await expect(page.locator(".section-heading .visually-hidden")).toContainText(`${defaultTeam.team} · ${defaultMap}`);
  await expect(page.locator(".section-heading > :not(.visually-hidden):visible").filter({ hasText: `${defaultTeam.team} · ${defaultMap}` })).toHaveCount(0);
  await expect(page.locator(".today-section .today-card")).toHaveCount(2);
  await expect(page.locator(".on-map-grid .today-card")).toHaveCount(2);
  await expect(page.locator(".today-section .today-also")).toContainText("Also from B Site");
  await expect(page.locator(".other-map-grid .today-card")).toHaveCount(0);

  const mixedTeam = index.groups.vct.find((team) => team.slug === "nrg");
  const mixedMap = mixedTeam.maps.find((map) => map.map === "corrode").map;
  await page.goto("/?team=nrg&map=corrode");

  const teamMap = page.locator(".section-heading .visually-hidden");
  const period = page.locator(".hero .selection-period");
  const todayHeading = page.getByRole("heading", { name: "Use today" });
  const onMapGrid = page.locator(".on-map-grid");
  const otherMapsHeading = page.getByRole("heading", { name: "From their other maps" });
  const otherMapGrid = page.locator(".other-map-grid");
  await expect(teamMap).toContainText(`${mixedTeam.team} · ${mixedMap[0].toUpperCase()}${mixedMap.slice(1)}`);
  await expect(period).toBeVisible();
  await expect(todayHeading).toBeVisible();
  await expect(onMapGrid).toBeVisible();
  await expect(otherMapsHeading).toBeVisible();
  await expect(otherMapGrid).toBeVisible();

  const [teamBounds, periodBounds, titleBounds, onMapBounds, otherHeadingBounds, sectionBounds] = await Promise.all([
    page.locator(".section-heading").boundingBox(),
    period.boundingBox(),
    todayHeading.boundingBox(),
    onMapGrid.boundingBox(),
    otherMapsHeading.boundingBox(),
    page.locator(".today-section").boundingBox(),
  ]);
  expect(teamBounds).not.toBeNull();
  expect(periodBounds).not.toBeNull();
  expect(titleBounds).not.toBeNull();
  expect(onMapBounds).not.toBeNull();
  expect(otherHeadingBounds).not.toBeNull();
  expect(sectionBounds).not.toBeNull();
  expect(teamBounds!.y).toBeGreaterThanOrEqual(periodBounds!.y + periodBounds!.height);
  await expect(page.locator(".section-heading > :not(.visually-hidden):visible").filter({ hasText: `${mixedTeam.team} · ${mixedMap[0].toUpperCase()}${mixedMap.slice(1)}` })).toHaveCount(0);
  expect(titleBounds!.y).toBeGreaterThanOrEqual(periodBounds!.y + periodBounds!.height);
  expect(Math.abs(titleBounds!.x - onMapBounds!.x)).toBeLessThanOrEqual(4);
  expect(otherHeadingBounds!.width).toBeGreaterThanOrEqual(sectionBounds!.width * 0.9);

  const onMapCards = onMapGrid.locator(":scope > .today-card");
  const otherMapCards = otherMapGrid.locator(":scope > .today-card");
  expect(await onMapCards.count()).toBeGreaterThan(0);
  expect(await otherMapCards.count()).toBeGreaterThan(0);
  await expect(otherMapCards.first().locator(".metric-group").last()).toHaveText(/^\d+ matches? on [A-Z][a-z]+$/);
  expect(await onMapGrid.locator(":scope > *").count()).toBe(await onMapCards.count());
  expect(await otherMapGrid.locator(":scope > *").count()).toBe(await otherMapCards.count());
  expect(await onMapGrid.evaluate((grid) => getComputedStyle(grid).gridTemplateColumns.split(" ").length)).toBe(2);
  expect(await otherMapGrid.evaluate((grid) => getComputedStyle(grid).gridTemplateColumns.split(" ").length)).toBe(2);
  const onMapBoundsList = await Promise.all((await onMapCards.all()).map((card) => card.boundingBox()));
  expect(Math.abs(onMapBoundsList.at(-1)!.x + onMapBoundsList.at(-1)!.width - onMapBounds!.x - onMapBounds!.width)).toBeLessThan(1);
  const onMapBottom = Math.max(...onMapBoundsList.map((bounds) => bounds!.y + bounds!.height));
  expect(otherHeadingBounds!.y).toBeGreaterThanOrEqual(onMapBottom);

  const vctRoundCount = Number(index.coverage.vct.rounds).toLocaleString("en-US");
  await page.getByRole("button", { name: "About the numbers" }).click();
  await expect(page.locator("#about-dialog .event-coverage").first()).toContainText(`${vctRoundCount} rounds`);
  await expect(page.locator("#about-dialog")).toContainText("Cast from means where the player stood when casting. Each counter covers the area around that cast spot.");
});