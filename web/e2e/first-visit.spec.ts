import { expect, test, type Page } from "@playwright/test";

// What a first visitor does in the first minutes: picks any team, uses only the keyboard,
// goes back, reloads, and writes a note. Every fixture value here is synthetic.

const fakeRead = (title: string, kind: string, feature: string) => ({
  feature, kind, title, headline: title, line: "Fake aggregate", detail: "Fake aggregate detail",
  side: "their_defence", plan: "Fake suggestion", use_today: true, matches_seen: 1,
  k: 8, n: 10, rate: 0.8, league_k: 2, league_n: 10, league_rate: 0.2, score: 1,
  watch: [], layer: { grid: 1, cells: [], spot: null, site: null },
});

/** Gives fake-bravo a second map and replaces the lists that make a page empty or full. */
async function installLists(page: Page, lists: Record<string, unknown[]>): Promise<void> {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const team = [...data.groups.vct, ...data.groups.gc].find((entry: { slug: string }) => entry.slug === "fake-bravo");
    team.maps = [...team.maps, { ...team.maps[0], map: "fakemapb" }];
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    Object.assign(data, { today: [], attack_plan: [], utility: [], weak_spots: [], habits: [], players: [], habit_items: [] }, lists);
    await route.fulfill({ response, json: data });
  });
}

test("a team without reads opens on a page that has content", async ({ page }) => {
  await installLists(page, {});
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await expect(page.locator(".side-nav-item.active")).toHaveCount(1);
  await expect(page.locator(".side-nav-item.active")).not.toHaveAttribute("data-view", "habits");
  await expect(page).not.toHaveURL(/view=habits/);
  await page.locator('.side-nav-item[data-view="habits"]').click();
  await expect(page.locator('.side-nav-item[data-view="habits"]')).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".page-content")).toContainText("No habits or player cards on Fakemapa.");
});

test("picking a team that has no reads never lands on empty headings", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  await page.getByRole("combobox", { name: "Team" }).selectOption("team-heretics");
  await expect(page).toHaveURL(/team=team-heretics/);
  await expect(page.locator(".side-nav-item.active")).not.toHaveAttribute("data-view", "habits");
  await expect(page.locator(".page-content")).not.toBeEmpty();
});

test("a team without reads opens on its own data, not on the Cloud9 roster", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  // Roso GC has one match and no page of its own, so the roster is all there is to open.
  for (const [team, view] of [["team-heretics", "operator"], ["evictix-gc", "operator"], ["roso-gc", "players"]]) {
    await page.getByRole("combobox", { name: "Team" }).selectOption(team);
    await expect(page).toHaveURL(new RegExp('team=' + team + '&'));
    await expect(page.locator(".side-nav-item.active")).toHaveAttribute("data-view", view);
  }
});

test("a page the app picked does not follow to the next team, and a page the reader picked does", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const team = page.getByRole("combobox", { name: "Team" });
  const active = page.locator(".side-nav-item.active");
  await team.selectOption("team-heretics");
  await expect(active).toHaveAttribute("data-view", "operator");
  await team.selectOption("fnatic");
  await expect(active).toHaveAttribute("data-view", "today");
  await page.locator('.side-nav-item[data-view="operator"]').click();
  await team.selectOption("sentinels");
  await expect(page.getByText(/matches on Abyss/).first()).toBeVisible();
  await expect(active).toHaveAttribute("data-view", "operator");
});

test("changing to a map with reads opens Use today again", async ({ page }) => {
  await page.goto("/?team=hyperspeed-golden&map=bind");
  const active = page.locator(".side-nav-item.active");
  await expect(active).not.toHaveAttribute("data-view", "today");
  await page.getByRole("combobox", { name: "Map" }).selectOption("split");
  await expect(active).toHaveAttribute("data-view", "today");
});

test("the Habits page shows a heading only above something", async ({ page }) => {
  await installLists(page, { weak_spots: [fakeRead("Fake weak spot", "weak_spot", "f")] });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&view=habits");
  const content = page.locator(".page-content");
  await expect(content.getByRole("heading", { name: "Weak spots" })).toBeVisible();
  await expect(content.getByRole("heading", { name: "Player cards" })).toHaveCount(0);
  await expect(content).not.toContainText("Counts are defence rounds");

  await page.goto("/?data=fake&team=fake-alpha&view=habits");
  await expect(content.getByRole("heading", { name: "Opponent habits" })).toBeVisible();
  await expect(content.getByRole("heading", { name: "Player cards" })).toBeVisible();
  await expect(content.getByRole("heading", { name: "Weak spots" })).toHaveCount(0);
  await expect(content).not.toContainText("No habits or player cards");
});

test("the keyboard keeps its place after a control redraws the page", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const nav = (view: string) => page.locator(`.side-nav-item[data-view="${view}"]`);
  await nav("situations").focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/view=situations/);
  await expect(nav("situations")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(nav("pool")).toBeFocused();

  const attack = page.locator('[data-action="situation-filter"][data-dimension="side"][data-value="attack"]');
  await attack.focus();
  await page.keyboard.press("Space");
  await expect(attack).toHaveAttribute("aria-pressed", "true");
  await expect(attack).toBeFocused();

  const map = page.getByRole("combobox", { name: "Map" });
  await map.focus();
  await map.selectOption("pearl");
  await expect(page).toHaveURL(/map=pearl/);
  await expect(map).toBeFocused();
});

test("Escape closes the Coach panel and returns to its button", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const open = page.locator('[data-action="coach-open"]');
  await open.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".coach-panel")).toBeVisible();
  await expect(open).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.locator('[data-action="coach-close"]')).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.locator(".coach-panel")).toHaveCount(0);
  await expect(open).toBeFocused();
});

test("choosing an example profile answers the first-visit question", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const question = page.locator(".coach-question");
  await expect(question).toBeVisible();
  await page.locator('[data-action="coach-open"]').click();
  for (const name of ["Trap-first", "Habit-first", "Info-first"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(question).toHaveCount(0);
  }
  await page.reload();
  await expect(page.locator(".today-card").first()).toBeVisible();
  await expect(question).toHaveCount(0);
});

test("one click pins a read straight after writing its note", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const card = page.locator(".today-card").first();
  await card.getByRole("button", { name: "Rate, pin or note" }).click();
  await card.getByRole("button", { name: "Note", exact: true }).click();
  const field = card.getByRole("textbox");
  await expect(field).toBeFocused();
  await page.keyboard.type("Ask who holds Garage");
  await card.getByRole("button", { name: "Pin to brief" }).click();
  await expect(card.locator(".coach-mark")).toHaveAttribute("aria-label", "Pinned");
  await expect(card.locator(".coach-note")).toHaveText("Ask who holds Garage");
  await expect(field).toHaveCount(0);

  await card.getByRole("button", { name: "Note", exact: true }).click();
  await expect(field).toHaveValue("Ask who holds Garage");
  await field.fill("Ask who holds Garage late");
  await card.getByRole("button", { name: "Note", exact: true }).click();
  await expect(field).toHaveCount(0);
  await expect(card.locator(".coach-note")).toHaveText("Ask who holds Garage late");
});

test("a note survives a reload before the field loses focus", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const card = page.locator(".today-card").first();
  await card.getByRole("button", { name: "Rate, pin or note" }).click();
  await card.getByRole("button", { name: "Note", exact: true }).click();
  await card.getByRole("textbox").pressSequentially("Half written");
  await page.reload();
  await expect(page.locator(".today-card").first().locator(".coach-note")).toHaveText("Half written");
});

test("Rounds to watch survives a reload, Back and Forward", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const panel = page.locator(".today-section > .watch-panel");
  await page.locator(".today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
  await expect(panel).toBeVisible();
  await expect(page).toHaveURL(/watch=1/);
  await page.reload();
  await expect(panel).toBeVisible();
  await page.goBack();
  await expect(page.locator(".today-card").first()).toBeVisible();
  await expect(panel).toHaveCount(0);
  await page.goForward();
  await expect(panel).toBeVisible();
  await page.locator('.side-nav-item[data-view="utility"]').click();
  await expect(page).not.toHaveURL(/watch=1/);
});

test("only maps the team has played are requested", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => {
    const match = new URL(request.url()).pathname.match(/\/data\/teams\/100-thieves-gc\/(\w+)\.json$/);
    if (match && match[1] !== "profile") asked.push(match[1]);
  });
  await page.goto("/?team=100-thieves-gc&map=abyss");
  await expect(page.locator("footer")).toBeVisible();
  const played = await page.evaluate(async () => {
    const index = await fetch("./data/index.json").then((response) => response.json());
    return [...index.groups.vct, ...index.groups.gc].find((entry: { slug: string }) => entry.slug === "100-thieves-gc").maps.map((entry: { map: string }) => entry.map);
  });
  expect(asked).toContain("abyss");
  expect(asked.filter((map) => !played.includes(map))).toEqual([]);
});

test("the browser tab carries the product name", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle("Tested Reads · Opponent scouting");
});

test("on a phone the chosen menu item stays in view", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const inView = (): Promise<boolean> => page.locator(".side-nav-item.active").evaluate((item) => {
    const box = item.getBoundingClientRect();
    return box.left >= 0 && box.right <= window.innerWidth;
  });
  await page.goto("/?team=flyquest-red&map=haven");
  expect(await inView()).toBe(true);
  await page.locator('.side-nav-item[data-view="pool"]').click();
  await expect(page).toHaveURL(/view=pool/);
  await expect.poll(inView).toBe(true);
  await page.reload();
  await expect(page.locator(".side-nav-item.active")).toHaveAttribute("data-view", "pool");
  await expect.poll(inView).toBe(true);
  expect(await page.evaluate(() => window.scrollX)).toBe(0);
});

test("on a phone no team's figures push the page sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const search of ["?team=evil-geniuses&map=abyss", "?team=leviat-n-esports&map=bind", "?team=swimtrek-blue&map=bind&view=situations"]) {
    await page.goto(`/${search}`);
    await expect(page.locator("footer")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth), search).toBe(390);
  }
});

test("a situation nobody played is said in words, never as 0 of 0", async ({ page }) => {
  const main = page.locator("main");
  const timeout = main.getByRole("heading", { name: "Right after a timeout" });
  await page.goto("/?team=flyquest-red&map=haven&view=situations&sit=attack,any,eco,tied,any");
  await expect(main.locator(".situation-result")).toHaveText("No rounds match");
  await expect(main).toContainText("No plants on A in these rounds");
  await expect(main).not.toContainText("0 of 0");

  await page.goto("/?team=flyquest-red&map=haven&view=situations&sit=defence,any,full,any,any");
  await expect(main.locator(".situation-result")).toContainText("38 of 64 rounds");
  await expect(timeout).toBeVisible();

  await page.goto("/?team=sentinels&map=haven&view=situations");
  await expect(main.locator(".situation-result")).toBeVisible();
  await expect(timeout).toHaveCount(0);
  await expect(main).not.toContainText("0 of 0");
});

test("a brief with no cards says so instead of leaving its heading bare", async ({ page }) => {
  await page.goto("/?team=team-heretics&map=icebox&view=brief");
  await expect(page.locator(".brief-items")).toHaveText("Strongest signalsNo cards to print for Icebox.");
  await page.goto("/?team=flyquest-red&map=haven&view=brief");
  await expect(page.locator(".brief-card").first()).toBeVisible();
  await expect(page.locator(".brief-items")).not.toContainText("No cards to print");
});

test("their attack puts the most planted site first, as its heading says", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven&view=situations&sit=attack,any,any,any,any");
  await expect(page.getByRole("heading", { name: "Plant share by site" })).toBeVisible();
  const shares = (await page.locator(".site-row-head strong:last-child").allTextContents()).map(Number.parseFloat);
  expect(shares).toHaveLength(3);
  expect(shares).toEqual([...shares].sort((a, b) => b - a));
  await expect(page.locator(".site-row.top-site")).toContainText("Site C");
  await expect(page.locator(".site-after")).toContainText("After planting C");
});

test("a weak spot's number is named a round win rate, not a habit rate", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven&view=habits");
  const spot = page.locator(".today-card", { hasText: "Their full-buy attack vs full buy" });
  await expect(spot.locator(".metric-count")).toContainText("10 of 31 won");
  await expect(spot.locator(".habit-rate-label")).toHaveText("Round win rate");
  await page.goto("/?team=2game-esports&map=haven&view=brief");
  const printed = page.locator(".brief-card", { hasText: "after winning the first duel" });
  await expect(printed.locator(".brief-habit-label")).toHaveText("Round win rate");
  await page.goto("/?team=flyquest-red&map=haven");
  await expect(page.locator(".today-card .habit-rate-label").first()).toHaveText("Habit rate");
});

test("a player whose lane comes from another map still gets a sentence", async ({ page }) => {
  await page.goto("/?team=100-thieves&map=bind&view=players");
  const card = page.locator(".roster-card", { has: page.getByRole("heading", { name: "neT", exact: true }) });
  await expect(card.locator(".roster-meta")).toContainText("Lotus · other map");
  await expect(card.locator(".player-status")).toHaveText("Lane varies on Lotus: each lane appears in less than 30% of attack rounds.");
  for (const other of await page.locator(".roster-card").all()) {
    expect(await other.locator(".player-brief-line, .player-status").count()).toBeGreaterThan(0);
  }
});

test("picking a team opens the map with the most of its rounds, not an empty one", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("combobox", { name: "Team" }).selectOption("cloud9-gc");
  await expect(page).toHaveURL(/team=cloud9-gc&map=lotus/);
  await expect(page.locator(".hero .selection-period")).toHaveText("6 matches · Jul 2026 – Aug 2026");
  await page.getByRole("combobox", { name: "Team" }).selectOption("flyquest-red");
  await expect(page).toHaveURL(/team=flyquest-red&map=haven/);
  await page.goto("/?team=cloud9-gc");
  await expect(page).toHaveURL(/map=lotus/);
});

test("the longest team names are shown whole on wide and narrow screens", async ({ page }) => {
  for (const width of [1440, 1024, 768, 390, 360]) {
    await page.setViewportSize({ width, height: 800 });
    for (const [team, map] of [["shopify-rebellion-gold", "ascent"], ["hyperspeed-golden", "split"]]) {
      await page.goto('/?team=' + team + '&map=' + map);
      const select = page.getByRole("combobox", { name: "Team" });
      await expect(select).toHaveValue(team);
      await page.evaluate(() => document.fonts.ready);
      const missing = await select.evaluate((element: HTMLSelectElement) => {
        const style = getComputedStyle(element);
        const probe = document.createElement("span");
        probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap";
        probe.style.font = style.font;
        probe.style.letterSpacing = style.letterSpacing;
        probe.textContent = element.selectedOptions[0]!.textContent!.trim();
        document.body.append(probe);
        const cut = probe.getBoundingClientRect().width - element.clientWidth;
        probe.remove();
        return Math.round(cut);
      });
      expect(missing, team + " is cut at " + width + "px").toBeLessThanOrEqual(1);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), team + " overflows at " + width + "px").toBeLessThanOrEqual(0);
    }
  }
});

test("the top buttons hold their labels on a phone", async ({ page }) => {
  for (const width of [390, 360]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/?team=flyquest-red&map=haven");
    await expect(page.getByRole("button", { name: "About the numbers" })).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    const outside = await page.locator(".topbar-actions button, .topbar-actions a").evaluateAll((buttons) => buttons.map((button) => {
      const range = document.createRange();
      range.selectNodeContents(button);
      const label = range.getBoundingClientRect();
      const box = button.getBoundingClientRect();
      return Math.max(box.left - label.left, label.right - box.right);
    }));
    expect(outside).toHaveLength(3);
    for (const gap of outside) expect(gap, "a label leaves its button at " + width + "px").toBeLessThanOrEqual(0);
  }
});

test("a habit and its player card compare with the same league rate", async ({ page }) => {
  for (const [team, map, player] of [["ghost-gaming", "abyss", "sarie"], ["puppy-thieves", "haven", "zoriental"]]) {
    await page.goto("/?team=" + team + "&map=" + map + "&view=habits");
    const row = page.locator(".habit-row", { hasText: player }).first();
    const gap = Number((await row.innerText()).match(/([+-][0-9.]+) pp/)?.[1]);
    const card = await page.locator(".player-card", { hasText: player }).filter({ hasText: "15 s after" }).innerText();
    const [, share, league] = (card.match(/([0-9]+)% share · league ([0-9]+)%/) ?? []).map(Number);
    expect(Math.abs(share - league - gap), player + " on " + map + ": " + share + "% minus " + league + "% against " + gap + " pp").toBeLessThanOrEqual(1);
  }
});

test("the big numbers in the top row stay clear of the words under them", async ({ page }) => {
  for (const width of [1920, 1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/?team=flyquest-red&map=haven");
    await page.locator(".kpi-strip").waitFor();
    await page.evaluate(() => document.fonts.ready);
    const overlaps = await page.locator(".kpi-strip > div").evaluateAll((cells) => cells.map((cell) => {
      const [number, words] = [cell.querySelector("strong")!, cell.querySelector("span")!];
      const style = getComputedStyle(number);
      const pen = document.createElement("canvas").getContext("2d")!;
      pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      const tail = pen.measureText(number.textContent!).actualBoundingBoxDescent;
      const mark = document.createElement("i");
      mark.style.cssText = "display:inline-block;width:0;height:0";
      number.append(mark);
      const baseline = mark.getBoundingClientRect().bottom;
      mark.remove();
      return { number: number.textContent, overlap: Math.round((baseline + tail - words.getBoundingClientRect().top) * 10) / 10 };
    }));
    expect(overlaps).toHaveLength(4);
    for (const { number, overlap } of overlaps) expect(overlap, `${number} runs into its words at ${width}px`).toBeLessThanOrEqual(0);
  }
});
