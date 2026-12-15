import { expect, test } from "@playwright/test";

for (const viewport of [{ width: 1440, height: 900 }, { width: 1280, height: 800 }]) {
  test(`Use today keeps card text on one line at ${viewport.width}x${viewport.height}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/?team=flyquest-red&map=haven");
    const cards = page.locator(".today-section .today-card");
    await expect(cards).toHaveCount(2);
    await page.evaluate(() => document.fonts.ready);
    for (const card of await cards.all()) {
      const titleLines = await card.locator(".today-line").evaluate((element) => {
        const range = document.createRange();
        range.selectNodeContents(element);
        return range.getClientRects().length;
      });
      expect(titleLines).toBe(1);
      const rate = await card.locator(".big-rate").boundingBox();
      const comparison = await card.locator(".comparison-suffix").boundingBox();
      expect(rate).not.toBeNull();
      expect(comparison).not.toBeNull();
      expect(Math.abs(rate!.y - comparison!.y)).toBeLessThanOrEqual(12);
      const labels = card.locator(".today-actions button:visible, .today-actions summary:visible");
      expect(await labels.count()).toBeGreaterThan(0);
      for (const label of await labels.all()) {
        const lines = await label.evaluate((element) => {
          const range = document.createRange();
          range.selectNodeContents(element);
          return range.getClientRects().length;
        });
        expect(lines).toBe(1);
      }
    }
    const section = await page.locator(".today-section").boundingBox();
    const map = await page.locator(".first-screen-grid > .map-panel").boundingBox();
    expect(map!.y).toBeGreaterThanOrEqual(section!.y + section!.height);
    expect(map!.width).toBeCloseTo(section!.width, 0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
  });
}

test("Use today keeps the map beside the cards at 1920px", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 900 });
  await page.goto("/?team=flyquest-red&map=haven");
  await expect(page.locator(".today-section .today-card")).toHaveCount(2);
  await expect(page.locator(".today-section .today-card").first().locator(".metric-group").last()).toHaveText("6 of 7 matches");
  const section = await page.locator(".today-section").boundingBox();
  const map = await page.locator(".first-screen-grid > .map-panel").boundingBox();
  expect(map!.x).toBeGreaterThanOrEqual(section!.x + section!.width);
  expect(map!.y).toBeLessThan(section!.y + section!.height);
});

test("desktop card details, controls, pickers and analysis panel follow the matchday layout", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.situations = { dims: [], fields: [], sites: [], cells: [], ...data.situations, scope: { matches: 7, start: null, end: null, defence: 0, attack: 0 } };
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
  await expect(card.locator(".metric-count")).toHaveText(" · 8 of 10 rounds with an early Alarmbot · 6 of 7 matches");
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
  await page.locator('[data-action="view"][data-view="operator"]').click();
  const tabs = page.locator(".side-nav");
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
  await expect(cards.first().locator(".today-metric strong")).toHaveText("80% Habit rate vs league 20%");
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
  await page.locator('[data-action="view"][data-view="habits"]').click();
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
  await page.addInitScript(() => {
    const prototype = CanvasRenderingContext2D.prototype;
    const paths = new WeakMap<CanvasRenderingContext2D, { x: number; y: number }[]>();
    const begin = prototype.beginPath;
    const move = prototype.moveTo;
    const line = prototype.lineTo;
    const stroke = prototype.stroke;
    const fill = prototype.fill;
    const arc = prototype.arc;
    const text = prototype.fillText;
    prototype.beginPath = function () { paths.set(this, []); return begin.call(this); };
    prototype.moveTo = function (x, y) { paths.get(this)?.push({ x, y }); return move.call(this, x, y); };
    prototype.lineTo = function (x, y) { paths.get(this)?.push({ x, y }); return line.call(this, x, y); };
    prototype.stroke = function (...args: Parameters<typeof stroke>) {
      if (this.strokeStyle === "#ffffff" && this.lineWidth === 2.5) {
        (this.canvas as any).routeCheck = { arrow: [...paths.get(this)!], markers: [], sites: [], siteLabels: [], leaders: [] };
      }
      const state = (this.canvas as any).routeCheck;
      if (state && this.strokeStyle === "#d4ff3f" && this.lineWidth === 2 && paths.get(this)?.length === 2) state.leaders.push([...paths.get(this)!]);
      return stroke.apply(this, args);
    } as typeof stroke;
    prototype.fill = function (...args: Parameters<typeof fill>) {
      const state = (this.canvas as any).routeCheck;
      if (state && this.fillStyle === "#ffffff" && paths.get(this)?.length === 3) state.head = [...paths.get(this)!];
      return fill.apply(this, args);
    } as typeof fill;
    prototype.arc = function (x, y, radius, ...rest) {
      const state = (this.canvas as any).routeCheck;
      if (state && radius === 8 && !state.ring) state.ring = { x, y };
      if (state && radius === 13 && !state.disc) state.disc = { x, y };
      if (state && radius === 11) state.markers.push({ x, y });
      if (state && radius === 14) state.sites.push({ x, y });
      return arc.call(this, x, y, radius, ...rest);
    };
    prototype.fillText = function (value, x, y, maxWidth) {
      const state = (this.canvas as any).routeCheck;
      if (state && this.textBaseline === "middle" && this.textAlign === "left") {
        const box = { left: x, right: x + Math.min(this.measureText(value).width, maxWidth ?? Infinity), top: y - 8, bottom: y + 8 };
        if (!state.routeLabel) state.routeLabel = box;
        else if (value.startsWith("Cast from:")) state.castLabel = box;
      }
      if (state && /^Site [ABC]$/.test(value)) {
        const width = this.measureText(value).width;
        state.siteLabels.push(this.textAlign === "center"
          ? { left: x - width / 2 - 3, right: x + width / 2 + 3, top: y - 3, bottom: y + 16 }
          : { left: x - 3, right: x + width + 3, top: y - 8.5, bottom: y + 8.5 });
      }
      return maxWidth === undefined ? text.call(this, value, x, y) : text.call(this, value, x, y, maxWidth);
    };
  });
  await page.goto("/?team=flyquest-red&map=haven");
  const first = page.locator(".today-section .today-card").first();
  await expect(first.locator(".today-line")).toContainText("cast from");
  await expect(first.locator(".today-metric strong")).toHaveText(/^\d+% Habit rate vs league \d+%$/);
  await expect(first.locator(".today-metric")).toContainText(/\d+ of \d+ rounds with an early Turret · \d+ of \d+ matches/);
  await expect(first.locator(".utility-route")).toContainText(/Route in: .+ · \d+ of \d+ attacker moves into/);
  await expect(page.locator("#map-canvas")).toHaveAttribute("data-route", "true");
  await expect(page.locator(".map-legend")).toContainText("→ route in: most common attacker move into the spot");
  await expect(page.locator(".map-legend .marker-key-symbol")).toHaveCSS("color", "rgb(212, 255, 63)");
  await expect(page.locator(".map-legend .route-key-symbol")).toHaveCSS("color", "rgb(255, 255, 255)");
  const checkGeometry = async (selector: string) => {
    const { state, width, height } = await page.locator(selector).evaluate((canvas: HTMLCanvasElement) => ({
      state: (canvas as any).routeCheck, width: canvas.getBoundingClientRect().width, height: canvas.getBoundingClientRect().height,
    }));
    expect(state).toBeTruthy();
    const [tail, tip] = state.arrow;
    expect(Math.hypot(tip.x - tail.x, tip.y - tail.y)).toBeGreaterThanOrEqual(44);
    expect(Math.hypot(tip.x - state.ring.x, tip.y - state.ring.y)).toBeCloseTo(10);
    expect(state.head).toHaveLength(3);
    expect(state.head[0]).toEqual(tip);
    expect((state.disc.x - state.ring.x) * (tip.x - tail.x) + (state.disc.y - state.ring.y) * (tip.y - tail.y)).toBeGreaterThan(0);
    const dx = tip.x - tail.x;
    const dy = tip.y - tail.y;
    expect(Math.max((state.routeLabel.left - tail.x) * dx, (state.routeLabel.right - tail.x) * dx)
      + Math.max((state.routeLabel.top - tail.y) * dy, (state.routeLabel.bottom - tail.y) * dy)).toBeLessThan(0);
    const disc = { left: state.disc.x - 13, right: state.disc.x + 13, top: state.disc.y - 13, bottom: state.disc.y + 13 };
    const boxes = [state.routeLabel, state.castLabel, disc];
    expect(state.sites).toHaveLength(3);
    expect(state.siteLabels.length).toBeGreaterThanOrEqual(3);
    for (const label of [state.routeLabel, state.castLabel]) {
      for (const site of state.sites) {
        expect(label.right <= site.x - 16 || label.left >= site.x + 16 || label.bottom <= site.y - 16 || label.top >= site.y + 16).toBe(true);
      }
      for (const siteLabel of state.siteLabels) {
        expect(label.right <= siteLabel.left || label.left >= siteLabel.right || label.bottom <= siteLabel.top || label.top >= siteLabel.bottom).toBe(true);
      }
      for (const [start, end] of state.leaders) {
        for (let step = 0; step <= 100; step += 1) {
          const x = start.x + (end.x - start.x) * step / 100;
          const y = start.y + (end.y - start.y) * step / 100;
          expect(x < label.left - 1 || x > label.right + 1 || y < label.top - 1 || y > label.bottom + 1).toBe(true);
        }
      }
    }
    for (let i = 0; i < boxes.length; i += 1) {
      const a = boxes[i];
      expect(a).toBeTruthy();
      for (const b of boxes.slice(i + 1)) expect(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom).toBe(true);
      for (let step = 0; step <= 100; step += 1) {
        const x = tail.x + (tip.x - tail.x) * step / 100;
        const y = tail.y + (tip.y - tail.y) * step / 100;
        expect(x < a.left - 1.25 || x > a.right + 1.25 || y < a.top - 1.25 || y > a.bottom + 1.25).toBe(true);
      }
    }
    for (const box of boxes.slice(0, 2)) {
      expect(box.left).toBeGreaterThanOrEqual(0);
      expect(box.right).toBeLessThanOrEqual(width);
      expect(box.top).toBeGreaterThanOrEqual(0);
      expect(box.bottom).toBeLessThanOrEqual(height);
      for (const marker of state.markers) {
        const x = Math.max(box.left, Math.min(marker.x, box.right));
        const y = Math.max(box.top, Math.min(marker.y, box.bottom));
        expect(Math.hypot(marker.x - x, marker.y - y)).toBeGreaterThanOrEqual(11);
      }
    }
  };
  await checkGeometry("#map-canvas");
  console.log("FlyQuest Red · Haven:", await first.locator(".today-line").innerText(), "|", await first.locator(".today-metric").innerText(), "|", await first.locator(".utility-route").innerText());
  const route = await first.locator(".utility-route").innerText();
  await page.goto("/?view=brief&team=flyquest-red&map=haven");
  await expect(page.locator(".brief-card .utility-route").first()).toHaveText(route);
  await expect(page.locator("#brief-map")).toHaveAttribute("data-route", "true");
  await checkGeometry("#brief-map");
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