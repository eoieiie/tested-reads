import { expect, test } from "@playwright/test";

test.use({ deviceScaleFactor: 2 });

test("Use today and brief stay within the viewport", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [{ feature: "c", kind: "utility", title: "Fake utility", headline: "Fake utility", line: "Fake detail", plan: "If a fake setup appears, clear it carefully.", side: "their_defence", k: 8, n: 10, league_k: 2, league_n: 10, league_rate: 0.2, score: 2, use_today: true, watch: [] }];
    await route.fulfill({ response, json: data });
  });
  for (const view of ["", "&view=brief"]) {
    await page.goto(`/?data=fake&team=fake-bravo&map=fakemapa${view}`);
    const cards = page.locator(view ? ".brief-card" : ".today-section .today-card");
    await expect(cards.first()).toBeVisible();
    for (const [width, height] of [[390, 844], [768, 800], [1280, 800], [1440, 900]]) {
      await page.setViewportSize({ width, height });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      for (const card of await cards.all()) {
        const bounds = (await card.boundingBox())!;
        expect(bounds.x).toBeGreaterThanOrEqual(0);
        expect(bounds.x + bounds.width).toBeLessThanOrEqual(width + 1);
        expect(await card.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
      }
    }
  }
});

test("player cards show the selected-map plan, sampled status and habit date", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/brief-test.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/brief-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [
      { player: "Fake One", agents: ["Skye", "Fade"], last_match: "2025-08-30", defence_samples: { fakemapa: 16 },
        lanes: { fakemapa: { site: "A", n: 10, share: 0.6 } }, habits: [
          { key: "fake", map: "fakemapa", agent: "breach", zone: "A Main", label: "Strong", k: 7, n: 10,
            league_rate: null, by_event: [], series: [{ date: "2025-04-12T00:00:00Z", event: "Fake Event", k: 7, n: 10 }] },
          { key: "other", map: "other", agent: "breach", zone: "B Main", label: "Strong", k: 7, n: 10,
            league_rate: null, by_event: [], series: [] },
        ] },
      { player: "Fake Two", agents: [], last_match: "2025-04-12", defence_samples: { fakemapa: 16 }, lanes: {}, habits: [] },
    ],
  } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [{ feature: "c", title: "Fake A setup", spot: "A Main", side: "their_defence", k: 7, n: 10,
      score: 3, plan: "If a fake setup appears, clear A Main carefully before your team commits through the narrow entrance.", watch: [
        { opponent: "Fake Rival", event: "A Very Long Fake Event Name For Wrapping", date: "2025-01-01", map_number: 2, round_number: 4 },
        { opponent: "Fake Rival", event: "A Very Long Fake Event Name For Wrapping", date: "2025-01-01", map_number: 2, round_number: 8 },
        { opponent: "Fake Rival", event: "A Very Long Fake Event Name For Wrapping", date: "2025-01-01", map_number: 2, round_number: 6 },
      ] }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&tab=players");
  const cards = page.locator(".roster-card");
  await expect(cards.first().locator(".player-brief-line")).toHaveText([
    "Your lane · A · 6/10 attack rounds60%lane A6 of 10 attack rounds", "Their risk · Fake A setup · A Main · 7/10Fake A setup70%7 of 10 rounds", "Today · If a fake setup appears, clear A Main carefully before your team commits through the narrow entrance.If a fake setup appears, clear A Main carefully before your team commits through the narrow entrance.",
    "Rounds · vs Fake Rival · A Very Long Fake Event Name For Wrapping · Map 2 · Rounds 4 and 8",
  ]);
  await expect(cards.first().locator(".player-lane")).toHaveAttribute("title", "Your lane · A · 6/10 attack rounds");
  await expect(cards.first().locator(".player-risk")).toHaveAttribute("title", "Their risk · Fake A setup · A Main · 7/10");
  await expect(cards.first().locator(".player-today .plan-condition")).toHaveText("If a fake setup appears,");
  await expect(cards.first().locator(".player-today .plan-action")).toHaveText("clear A Main carefully before your team commits through the narrow entrance.");
  await expect(cards.first().locator(".player-today .plan-action")).toHaveCSS("font-size", "18px");
  await page.setViewportSize({ width: 390, height: 844 });
  const activeTab = (await page.locator('.side-nav-item.active').boundingBox())!;
  const firstContent = (await page.locator('.shared-operator, .roster-card').first().boundingBox())!;
  expect(activeTab.y + activeTab.height <= firstContent.y || firstContent.y + firstContent.height <= activeTab.y || activeTab.x + activeTab.width <= firstContent.x || firstContent.x + firstContent.width <= activeTab.x).toBe(true);
  for (const card of await cards.all()) {
    expect(await card.evaluate((element) => [...element.querySelectorAll('*')].every((child) => child.getBoundingClientRect().right <= element.getBoundingClientRect().right + 1))).toBe(true);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  for (const line of await cards.first().locator(".player-brief-line").all()) {
    expect(await line.evaluate((el) => getComputedStyle(el).whiteSpace)).toBe("normal");
    expect(await line.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  for (const line of await cards.first().locator(".player-brief-line").all().then((lines) => lines.slice(2))) {
    expect(await line.evaluate((el) => {
      const range = document.createRange();
      range.selectNodeContents(el);
      return new Set([...range.getClientRects()].map((rect) => rect.y)).size;
    })).toBeGreaterThan(1);
  }
  await expect(cards.nth(1).locator(".player-status")).toHaveCount(0);
  await expect(cards.first().locator(".player-lane .player-rate")).toHaveText("60%");
  await expect(cards.nth(1).getByRole("button", { name: "Habits", exact: true })).toHaveCount(0);
  await cards.first().getByRole("button", { name: "Habits", exact: true }).click();
  const buttons = cards.first().locator(".player-habit-actions button");
  await expect(buttons).toHaveText(["Print player", "Habits", "All maps"]);
  const boxes = await buttons.evaluateAll((elements) => elements.map((el) => ({ y: el.getBoundingClientRect().y, height: el.getBoundingClientRect().height })));
  expect(boxes[0].height).toBe(boxes[1].height);
  expect(boxes[1].height).toBe(boxes[2].height);
  const widths = await buttons.evaluateAll((elements) => elements.map((el) => el.getBoundingClientRect().width));
  expect(Math.max(...widths) - Math.min(...widths)).toBeLessThan(1);
  expect(widths[0]).toBeCloseTo(Math.min(160, ((await cards.first().locator(".player-habit-actions").boundingBox())!.width - 16) / 3), 1);
  expect((await cards.nth(1).getByRole("button", { name: "Print player" }).boundingBox())!.width).toBe(widths[0]);
  await page.setViewportSize({ width: 1280, height: 800 });
  expect((await cards.first().boundingBox())!.y).toBe((await cards.nth(1).boundingBox())!.y);
  const desktopBoxes = await buttons.evaluateAll((elements) => elements.map((el) => ({ y: el.getBoundingClientRect().y, width: el.getBoundingClientRect().width })));
  expect(desktopBoxes[0].width).toBeCloseTo(Math.min(160, ((await cards.first().locator(".player-habit-actions").boundingBox())!.width - 16) / 3), 1);
  expect(Math.max(...desktopBoxes.map((box) => box.width)) - Math.min(...desktopBoxes.map((box) => box.width))).toBeLessThan(1);
  expect(new Set(desktopBoxes.map((box) => box.y)).size).toBe(1);
  expect((await cards.nth(1).getByRole("button", { name: "Print player" }).boundingBox())!.width).toBe(desktopBoxes[0].width);
  await expect(cards.first().locator(".player-habit h4")).toContainText("on Breach");
  await expect(cards.first().locator(".habit-rate")).toHaveText("70%");
  await expect(cards.first().locator(".habit-headline-meta")).toContainText("7 of 10 defence rounds with a position sample · Fakemapa");
  await expect(cards.first().locator(".habit-headline-bar")).toHaveCSS("height", "8px");
  for (const [width, height] of [[390, 844], [768, 800], [1280, 800], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    for (const card of await cards.all()) {
      expect(await card.evaluate((element) => [...element.querySelectorAll('*')].every((child) => child.getBoundingClientRect().right <= element.getBoundingClientRect().right + 1))).toBe(true);
    }
    const tab = (await page.locator('.side-nav-item.active').boundingBox())!;
    const content = (await page.locator('.shared-operator, .roster-card').first().boundingBox())!;
    expect(tab.y + tab.height <= content.y || content.y + content.height <= tab.y || tab.x + tab.width <= content.x || content.x + content.width <= tab.x).toBe(true);
  }
  await expect(cards.first().getByLabel("Goal start")).toHaveValue("2025-08-31");
  await expect(cards.first()).toContainText("Data through 2025-04-12");
  await expect(cards.first().locator(".roster-card-head .agent-badge")).toHaveCount(2);
  const header = cards.first().locator(".roster-card-head");
  const checkHeader = async () => {
    const boxes = await header.locator(".agent-badge, .roster-identity").evaluateAll((elements) => elements.map((element) => {
      const { x, y, width, height } = element.getBoundingClientRect();
      return { x, y, width, height };
    }));
    const head = (await header.boundingBox())!;
    expect(boxes[0].x - head.x).toBeCloseTo(0, 0);
    expect(boxes[1].x - boxes[0].x - boxes[0].width).toBeCloseTo(8, 0);
    expect(boxes[2].x - boxes[1].x - boxes[1].width).toBeCloseTo(8, 0);
    expect(Math.abs(boxes[2].y + boxes[2].height / 2 - boxes[0].y - boxes[0].height / 2)).toBeLessThan(1);
  };
  await checkHeader();
  await page.evaluate(() => {
    document.body.classList.add("printing-player");
    document.querySelector(".roster-card")!.classList.add("print-player-target");
  });
  await page.emulateMedia({ media: "print" });
  await expect(cards.first().locator(".roster-card-head .agent-badge").first()).toBeVisible();
  await expect(cards.first()).toHaveCSS("background-color", "rgb(242, 243, 239)");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(cards.first()).toHaveCSS("color", "rgb(17, 17, 20)");
  await expect(cards.first().locator(".player-rate").first()).toHaveCSS("color", "rgb(77, 124, 15)");
  await expect(cards.first().locator(".player-lane .player-rate")).toBeVisible();
  await expect(cards.first().locator(".player-lane .player-bar i")).toHaveCSS("background-color", "rgb(77, 124, 15)");
  await expect(cards.first().locator("h3")).toHaveCSS("font-size", "36px");
  await expect(cards.first().locator(".player-lane > .visually-hidden")).toHaveCSS("position", "static");
  await expect(cards.first().locator(".player-risk .player-visual")).toBeHidden();
  await expect(cards.first()).not.toContainText("Dated history entries: 0");
  await checkHeader();
  const pdf = await page.pdf({ printBackground: true });
  expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
  await page.emulateMedia({ media: "screen" });
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(11, 11, 13)");
  await expect(cards.first().locator(".player-rate").first()).toHaveCSS("color", "rgb(212, 255, 63)");
});

test("brief shows three numbered cast-from markers matching its list", async ({ page }) => {
  let markerCount = 3;
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [1, 2, 3].slice(0, markerCount).map((number) => ({
      feature: "c", title: `Fake setup ${number}`, spot: "A Main", side: "their_defence", k: 7, n: 10, rate: 0.7, league_rate: 0.2, score: 4 - number,
      plan: "Clear the setup.", watch: [1, 2, 3].map((round_number) => ({ opponent: "Fake Rival", event: "Fake Event", map_number: 2, round_number })),
      layer: { grid: 64, cells: [], site: null, spot: { name: "A Main", u: number / 5, v: number / 5 } },
    }));
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&view=brief");
  await expect(page.getByRole("heading", { name: "Use today on the map" })).toBeVisible();
  await expect(page.locator("#brief-map")).toHaveAttribute("data-markers", "1,2,3");
  await expect(page.locator(".brief-card-number")).toHaveText(["1.", "2.", "3."]);
  await expect(page.locator(".brief-card h3")).toHaveText(["Fake setup 1", "Fake setup 2", "Fake setup 3"]);
  await expect(page.locator(".brief-header .app-logo")).toBeVisible();
  for (const card of await page.locator(".brief-card").all()) {
    await expect(card.locator(".brief-card-heading .ability-icon")).toHaveCount(1);
    await expect(card.locator(".brief-rate")).toHaveText("70%");
  }
  await page.emulateMedia({ media: "print" });
  await expect(page.locator(".brief-page")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  for (const card of await page.locator(".brief-card").all()) {
    await expect(card).toHaveCSS("break-inside", "avoid");
    await expect(card).toHaveCSS("print-color-adjust", "exact");
    await expect(card).toHaveCSS("border-top-width", "0px");
  }
  await page.emulateMedia({ media: "screen" });
  await expect(page.locator(".brief-evidence").first()).toContainText("vs Fake Rival · Fake Event · Map 2 · Rounds 1 and 2");
  await expect(page.locator(".brief-legend")).toContainText("1-3: cast from, numbered as in the list");
  for (const [count, legend] of [[2, "1-2"], [1, "1"]] as const) {
    markerCount = count;
    await page.reload();
    await expect(page.locator("#brief-map")).toHaveAttribute("data-markers", count === 2 ? "1,2" : "1");
    await expect(page.locator(".brief-legend")).toContainText(`${legend}: cast from, numbered as in the list`);
  }
});

test("brief print uses a light palette and a separately drawn light map", async ({ page }) => {
  await page.goto("/?view=brief&team=flyquest-red&map=haven");
  const screenMap = page.locator("#brief-map");
  const printMap = page.locator("#brief-map-print");
  const rate = page.locator(".brief-rate").first();
  await expect(screenMap).toBeVisible();
  await page.emulateMedia({ media: "print" });
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(page.locator(".brief-page")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(page.locator(".brief-page")).toHaveCSS("color", "rgb(17, 17, 20)");
  await expect(rate).toHaveCSS("color", "rgb(77, 124, 15)");
  await expect(page.locator(".brief-card").first()).toHaveCSS("background-color", "rgb(242, 243, 239)");
  await expect(page.locator(".brief-card .ability-well").first()).toHaveCSS("background-color", "rgba(255, 181, 71, 0.14)");
  await expect(page.locator(".brief-card .ability-well .ability-icon").first()).toHaveCSS("color", "rgb(135, 80, 0)");
  await expect(page.locator(".brief-bar i").first()).toHaveCSS("background-color", "rgb(77, 124, 15)");
  await expect(page.locator(".brief-bar.league i").first()).toHaveCSS("background-color", "rgb(154, 154, 161)");
  await expect(screenMap).toBeHidden();
  await expect(printMap).toBeVisible();
  const luminance = await printMap.evaluate((canvas: HTMLCanvasElement) => {
    const { width, height } = canvas;
    const pixels = canvas.getContext("2d")!.getImageData(Math.floor(width / 4), Math.floor(height / 4), Math.floor(width / 2), Math.floor(height / 2)).data;
    let sum = 0;
    for (let i = 0; i < pixels.length; i += 4) sum += 0.2126 * pixels[i] + 0.7152 * pixels[i + 1] + 0.0722 * pixels[i + 2];
    return sum / (pixels.length / 4);
  });
  expect(luminance).toBeGreaterThan(150);
  await page.emulateMedia({ media: "screen" });
  await expect(page.locator(".brief-page")).toHaveCSS("background-color", "rgb(11, 11, 13)");
  await expect(rate).toHaveCSS("color", "rgb(212, 255, 63)");
  await expect(screenMap).toBeVisible();
  await expect(printMap).toBeHidden();
});

test("brief and player cards keep the first two cross-match references", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/cross-match.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/cross-match.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [{ player: "Fake Player", agents: [], habits: [], lanes: { fakemapa: { site: "A", n: 10, share: 0.6 } } }],
  } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [{ feature: "c", title: "Fake setup", spot: "A Main", side: "their_defence", score: 3, k: 7, n: 10,
      plan: "Expect a fake setup. Clear it.", watch: ["First", "Second", "Third"].map((opponent, index) => ({
        opponent, event: "Fake Event", date: "2025-01-01", map_number: 1, round_number: 5 - index,
      })) }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&view=brief");
  await expect(page.locator(".brief-evidence")).toHaveText("Evidence: vs First · Fake Event · Map 1 · Round 5; vs Second · Fake Event · Map 1 · Round 4");
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&tab=players");
  await expect(page.locator(".player-brief-line").filter({ hasText: /^Today ·/ }).locator(".visually-hidden")).toHaveText("Today · Expect a fake setup. Clear it.");
  await expect(page.locator(".player-today > [aria-hidden=true]")).toHaveText("Expect a fake setup. Clear it.");
  await expect(page.locator(".player-brief-line").filter({ hasText: /^Rounds ·/ })).toHaveText("Rounds · vs First · Fake Event · Map 1 · Round 5; vs Second · Fake Event · Map 1 · Round 4");
});