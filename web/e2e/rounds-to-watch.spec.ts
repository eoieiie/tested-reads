import { expect, test } from "@playwright/test";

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
      matches_total: 3,
      passes: true,
      validated: true,
      k: 2,
      n: 3,
      rate: 2 / 3,
      league_k: 1,
      league_n: 3,
      league_rate: 1 / 3,
      score: 1,
      watch: [{ event: "VCT Fake Event", date: "2026-01-01", map_number: 2, round_number: 14, t: 0, note: "Synthetic fake round" }],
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
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  await expect(page.locator(".selection-period")).toHaveText("Data period: 2026-01-01");

  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(3);
  await expect(page.locator(".legend-title")).toHaveText("Synthetic A Main layer");
  await expect(cards.nth(1)).toHaveClass(/selected/);
  await expect(cards.nth(1)).toHaveAttribute("data-layer-name", await page.locator(".legend-title").textContent() ?? "");
  await expect(cards.nth(0)).not.toHaveClass(/selected/);
  await expect(page.locator(".legend-label")).toHaveText("rounds");
  const todayText = await page.locator(".today-section").innerText();
  const textWithoutDate = todayText.replace(/Data period: \d{4}-\d{2}-\d{2}(?: to \d{4}-\d{2}-\d{2})?/, "");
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
  await expect(firstRow.locator(".watch-row-main")).toContainText(/Map\s+\d+\s+·\s+Round\s+\d+\s+·\s+0:\d{2}/);
  await expect(firstRow.locator(".watch-row-meta")).toContainText(/VCT Fake Event · 2026-01-01/);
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
      matches_seen: 2, matches_total: 3, passes: true, validated: true, k: 2, n: 3, rate: 2 / 3,
      league_k: 1, league_n: 3, league_rate: 1 / 3, score: 1, watch: [],
      layer: { name: "Synthetic tab layer", grid: 64, cells: [[1, 2, 1]], spot: null, site: null },
    };
    data.today = [{ ...layeredItem, feature: "f", title: "Synthetic weak spot", headline: "Their defence weak spot", layer: null }];
    data.attack_plan = [layeredItem];
    await route.fulfill({ response, json: data });
  });

  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.locator(".legend-title")).toHaveText("All player positions");
  await expect(page.locator(".today-card")).not.toHaveClass(/selected/);
  await page.locator(".today-card").click();
  await expect(page.locator(".today-card")).not.toHaveClass(/selected/);
  await expect(page.locator(".legend-title")).toHaveText("All player positions");
});

test("Use today keeps a non-empty fallback card when a fake team-map has no items", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  let empty = false;
  await page.route("**/data-fake/teams/fake-alpha/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = empty ? [] : [{
      feature: "a40", title: "Synthetic fake item", headline: "Synthetic fake item", line: "Fake aggregate",
      stat: "1/2", side: "their_defence", plan: "Fake suggestion", use_today: true, matches_seen: 1,
      matches_total: 2, k: 1, n: 2, rate: 0.5, league_k: 1, league_n: 3, league_rate: 1 / 3,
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
  await expect(page.locator(".today-section")).toBeVisible();
  await expect(page.locator(".today-grid > *")).toHaveCount(1);
  await expect(page.locator(".today-empty-card")).toContainText("No supported pattern");
});

test("the fake index default drives selection and user-facing labels", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const alpha = data.groups.vct.find((entry: { slug: string }) => entry.slug === "fake-alpha");
    alpha.team = "1234";
    data.default = { team: alpha.slug, map: alpha.maps[0].map };
    data.cloud9_opponents = ["fake-bravo", "fake-alpha"];
    data.event_coverage = {
      vct: { events: ["VCT Fake Kickoff", "Masters Fake"], data_period: { start: "2025-01-01", end: "2025-08-31" } },
      gc: { events: ["Game Changers Fake"], data_period: { start: "2025-02-01", end: "2025-02-01" } },
    };
    for (const group of Object.values(data.validation) as { features: Record<string, Record<string, unknown>>; passed: string[] }[]) {
      for (const feature of ["a40", "c", "f"]) {
        const metric = group.features[feature];
        metric.model_rate = 0.6;
        metric.baseline_rate = 0.4;
        metric.difference_interval = [0.05, 0.35];
        metric.n = 4038;
        metric.team_specific = feature === "c";
        metric.team_specific_check = {
          real_edge: 0.2,
          other_team_edge: -0.02,
          difference: 0.22,
          difference_interval: [0.1, 0.3],
          placebo_rate: 0.3,
          league_rate: 0.4,
        };
      }
      const timing = group.features.e;
      timing.model_rate = 0.3;
      timing.baseline_rate = 0.4;
      timing.difference_interval = [-0.15, -0.05];
    }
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

  await page.getByRole("button", { name: "About the numbers" }).click();
  const dialog = page.locator("#about-dialog");
  await expect(dialog.locator(".team-specific-table tbody tr")).toHaveCount(6);
  await expect(dialog).toContainText(
    "Only these signals kept their edge when we swapped in another team's history: Utility (VCT, Game Changers).",
  );
  await expect(dialog).toContainText("4,038");
  await expect(dialog).toContainText("VCT: VCT Fake Kickoff and Masters Fake (2025-01-01 to 2025-08-31)");
  await expect(dialog).toContainText("Game Changers: Game Changers Fake (2025-02-01)");
  await expect(dialog.locator(".validation-table:not(.team-specific-table)").first()).toContainText("Held-out edge vs league");
  await expect(dialog.locator(".validation-table:not(.team-specific-table)").first()).toContainText(
    "+20.0 pp [+5.0 pp, +35.0 pp]",
  );
  await expect(dialog.locator(".validation-table:not(.team-specific-table)").first()).toContainText(
    "+0.10 s [+0.05 s, +0.15 s]",
  );
  await expect(dialog).toContainText("(30.0% vs 40.0%)");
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
    data_period: { start: "2026-01-01", end: "2026-01-01" },
    groups,
    validation: { vct: { features: {} }, gc: { features: {} } },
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
    await expect(page.locator(".today-section")).toBeVisible();
    await expect(page.locator(".today-grid > *")).toHaveCount(1);
    await expect(page.locator(".today-empty-card")).toBeVisible();
  }
});

test("Use today renders scope, league note, and descriptive-card rules", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const item = {
      feature: "a40", title: "Synthetic scope card", headline: "Synthetic scope headline", line: "Fake aggregate",
      stat: "2/3", plan: "Fake plan", use_today: true, matches_seen: 2, matches_total: 3,
      passes: true, validated: true, k: 2, n: 3, rate: 2 / 3, league_k: 1, league_n: 3,
      league_rate: 1 / 3, score: 1, watch: [], layer: null,
    };
    data.today = [
      { ...item, title: "All maps", scope: "all_maps", note: "Also common in the league", team_specific: false },
      { ...item, title: "Other map", scope: "other_map", map: "Breeze", note: "Seen on another map", team_specific: false },
      { ...item, title: "Descriptive", descriptive: true, note: "Descriptive sample", plan: "Do not show this plan" },
    ];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");

  const cards = page.locator(".today-card");
  await expect(cards).toHaveCount(3);
  await expect(cards.nth(0).locator(".today-scope")).toHaveText("All maps");
  await expect(cards.nth(0)).toContainText("Also common in the league");
  await expect(cards.nth(1).locator(".today-scope")).toHaveText("Breeze");
  await expect(cards.nth(1).locator(".scope-hint")).toHaveText("Other map");
  await expect(cards.nth(1)).toContainText("Seen on another map");
  await expect(cards.nth(1)).toContainText("Also common in the league");
  await expect(cards.nth(2)).toHaveClass(/descriptive/);
  await expect(cards.nth(2).locator(".today-scope")).toHaveText("Descriptive");
  await expect(cards.nth(2)).toContainText("Descriptive sample");
  await expect(cards.nth(2)).not.toContainText("Plan for it");
  await expect(cards.nth(2)).not.toContainText("Do not show this plan");
});

test("self-scout uses private-team copy and labels the block", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.self_scout = true;
    data.today = [{
      feature: "a40", title: "Synthetic public headline", headline: "Synthetic public headline",
      self_headline: "Synthetic self headline", self_plan: "Synthetic self plan", line: "Fake aggregate",
      stat: "2/3", plan: "Not the self plan", use_today: true, matches_seen: 2, matches_total: 3,
      passes: true, validated: true, k: 2, n: 3, rate: 2 / 3, league_k: 1, league_n: 3,
      league_rate: 1 / 3, score: 1, watch: [], layer: null,
    }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");

  await expect(page.getByRole("heading", { name: "What opponents can read about you" })).toBeVisible();
  await expect(page.locator(".self-scout-tag")).toHaveText("Self-scout");
  await expect(page.locator(".today-card")).toContainText("Synthetic self headline");
  await expect(page.locator(".today-card")).toContainText("Synthetic self plan");
  await expect(page.locator(".today-card")).not.toContainText("Synthetic public headline");
});

test("Brief opens a printable one-page A4 landscape PDF", async ({ page }) => {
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
    const top = {
      feature: "a40", title: "Synthetic brief top", headline: "Synthetic brief headline", line: "Fake aggregate",
      stat: "4/6 · league 2/6", plan: "Synthetic brief plan", use_today: true, matches_seen: 4, matches_total: 6,
      passes: true, validated: true, k: 4, n: 6, rate: 2 / 3, league_k: 2, league_n: 6,
      league_rate: 1 / 3, score: 4, watch: [], scope: "on_map",
      layer: { name: "Synthetic brief layer", grid: 10, cells: [[1, 2, 1]], spot: null, site: null },
    };
    const filler = { ...top, feature: "f", title: "Synthetic brief filler", headline: "Synthetic brief filler", descriptive: true, layer: null, plan: "" };
    data.attack_plan = [top];
    data.today = [top, filler];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");
  const [brief] = await Promise.all([
    page.waitForEvent("popup"),
    page.getByRole("button", { name: "Brief (PDF)" }).click(),
  ]);

  await expect(brief).toHaveURL(/view=brief&team=fake-bravo&map=fakemapa&data=fake/);
  await expect(brief.getByRole("heading", { name: "Synthetic brief headline" })).toBeVisible();
  await expect(brief.locator(".brief-header")).toContainText("Data period: 2025-01-16 to 2025-08-31");
  await expect(brief.locator(".brief-card")).toHaveCount(2);
  await expect(brief.locator(".brief-map .legend-title")).toHaveText("Synthetic brief layer");
  await expect(brief.locator(".brief-notice")).toContainText("Official GRID esports data");
  await brief.getByRole("button", { name: "Print" }).click();
  await expect(brief.locator("html")).toHaveAttribute("data-print-called", "true");
  const pdf = await brief.pdf({ printBackground: true });
  expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
});

test("About the numbers uses English measurement names and not-built labels", async ({ page }) => {
  await page.goto("/?data=fake&team=fake-alpha");
  await page.getByRole("button", { name: "About the numbers" }).click();

  const dialog = page.locator("#about-dialog");
  const measurements = dialog.locator(".validation-table:not(.team-specific-table)").first();
  await expect(measurements).toContainText("First-duel location");
  await expect(measurements).toContainText("Next-round buy");
  await expect(measurements).toContainText("Retake timing");
  await expect(measurements).not.toContainText("Other candidate");
  await expect(measurements).not.toContainText("first_duel_spot");
  await expect(dialog).toContainText("these passed: VCT: Attack plan (0:20, descriptive), Attack plan (0:40)");
  await expect(dialog).toContainText("Team-specific check");
  await expect(dialog.locator(".team-specific-table tbody tr")).toHaveCount(6);
  await expect(dialog).not.toContainText("a20");
  await expect(dialog).not.toContainText("a40");
  await expect(dialog.locator(".not-built").first()).toHaveText(
    "Not built: First-duel location, Next-round buy, Retake timing.",
  );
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

test("Attack plan does not repeat the primary passing item in its list", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const sample = {
      feature: "a40", title: "Synthetic top", headline: "Synthetic top passing item", line: "Fake aggregate",
      stat: "4/6 · league 2/6", side: "their_defence", plan: "Fake suggestion", use_today: false,
      matches_seen: 4, matches_total: 6, passes: true, validated: true, k: 4, n: 6, rate: 2 / 3,
      league_k: 2, league_n: 6, league_rate: 1 / 3, score: 1, watch: [],
    };
    data.attack_plan = [sample, { ...sample, title: "Synthetic second", headline: "Synthetic second passing item", stat: "3/5 · league 2/5" }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=attack_plan");

  await expect(page.locator(".conclusion-primary")).toContainText("Synthetic top passing item");
  await expect(page.locator(".conclusion-primary")).toContainText("4/6 · league 2/6");
  await expect(page.locator(".conclusion-primary")).toContainText("at 0:40");
  await expect(page.locator(".tabs small")).toHaveCount(0);
  await expect(page.locator(".recommendation-list .recommendation-row")).toHaveCount(1);
  await expect(page.locator(".recommendation-list")).toContainText("Synthetic second passing item");
  await expect(page.locator(".recommendation-list")).not.toContainText("Synthetic top passing item");
});

test("attack plan, utility, and weak-spot summaries start with their time", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.attack_plan = [];
    data.utility = [];
    data.weak_spots = [];
    data.attack_plan_summary = "NRG look like the league here.";
    data.utility_summary = "NRG clear A late.";
    data.weak_spots_summary = "NRG leave B exposed.";
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=attack_plan");

  await expect(page.locator(".conclusion")).toHaveText("At 0:40, NRG look like the league here.");
  await page.getByRole("button", { name: "Utility to clear" }).click();
  await expect(page.locator(".conclusion")).toHaveText("At 0:20, NRG clear A late.");
  await page.getByRole("button", { name: "Weak spots" }).click();
  await expect(page.locator(".conclusion")).toHaveText("At 0:40, NRG leave B exposed.");
});

test("Operator view shows holders, timed layers, and its descriptive note", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await expect(page.locator('.habit-switch button[data-view="players"]')).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Operator", exact: true }).click();
  expect(pageErrors).toEqual([]);
  await expect(page.locator('.habit-switch button[data-view="operator"]')).toHaveAttribute("aria-pressed", "true");

  await expect(page.locator(".operator-summary .method-note")).toContainText("Descriptive, not a prediction");
  await expect(page.getByRole("button", { name: "Show 0–20 s holder layer" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show 20–40 s holder layer" })).toBeVisible();
  await expect(page.locator(".operator-window-grid section h4")).toHaveText(["0–20 s", "20–40 s"]);
  await expect(page.locator(".operator-summary")).toContainText("Operator in 30/90 defence rounds");
  await expect(page.locator(".operator-summary")).toContainText("Main holder Player09 (Sova) 9/30 rounds · someone else 21/30");
  await expect(page.locator(".operator-summary h4").filter({ hasText: "Holders" }).locator("+ ul")).toContainText(
    "Player09 · Sova · 9/30 Operator rounds",
  );
  const spot = page.locator(".operator-window-grid section").first().locator("li").first();
  const forward = page.locator(".operator-summary > ul").nth(1).locator("li").first();
  const spotCount = (await spot.textContent())?.match(/(\d+)\/(\d+)/);
  const forwardCount = (await forward.textContent())?.match(/(\d+)\/(\d+)/);
  expect(spotCount?.[2]).toBe("22");
  expect(forwardCount?.[2]).toBe(spotCount?.[2]);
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
  await page.getByRole("button", { name: "Operator", exact: true }).click();
  await expect(page.locator('.habit-switch button[data-view="operator"]')).toHaveAttribute("aria-pressed", "true");

  await expect(page.locator(".operator-summary h3")).toContainText("All maps");
});

test("the 1280px scouting layout has no horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/?data=fake&team=fake-bravo&tab=habits");
  await page.getByRole("button", { name: "Operator", exact: true }).click();
  const widths = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
  }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.body).toBeLessThanOrEqual(widths.viewport);
});

test("player cards mirror the habit player's agent and k/n", async ({ page }) => {
  await page.goto("/?data=fake&tab=habits");
  const rows = page.locator(".habit-row");
  await expect(rows.first()).toBeVisible();
  const cards = page.locator(".player-card:not(.muted)");
  await expect(cards).toHaveCount(await rows.count());

  for (let index = 0; index < await rows.count(); index += 1) {
    const row = rows.nth(index);
    const card = cards.nth(index);
    const player = await row.locator(".habit-select strong").textContent();
    const details = await row.locator(".habit-select span").textContent();
    const cardDetails = await card.locator(":scope > span").first().textContent();
    const rowKn = await row.locator(":scope > span").first().textContent();
    const cardMetrics = await card.locator(":scope > span").nth(1).textContent();

    expect(await card.locator("strong").textContent()).toBe(player);
    expect(cardDetails).toBe(details?.replace(/^\(([^)]*)\)/, "$1"));
    expect(cardMetrics?.split(" · ")[0]).toBe(rowKn?.trim());
  }
});