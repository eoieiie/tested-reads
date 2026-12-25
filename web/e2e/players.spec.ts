import { expect, test } from "@playwright/test";

test("player cards use the group roster, fall back by map and print one card", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/vct.json" };
    const team = data.groups.vct.find((entry: { slug: string }) => entry.slug === "fake-bravo");
    team.maps.push({ ...team.maps[0], map: "other" });
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/vct.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [
      { player: "Fake One", agents: ["Sova"], lanes: { fakemapa: { site: "A", share: 0.6, n: 10 } }, habits: [
        { key: "one", map: "fakemapa", agent: "Sova", zone: "A Main", label: "Strong", league_rate: 0.3, k: 7, n: 10, by_event: [], series: [] },
      ] },
      { player: "Fake Two", agents: ["Jett"], lanes: { other: { site: "B", share: 0.75, n: 20 } }, habits: [
        { key: "two", map: "other", agent: "Jett", zone: "B Main", label: "Lean", league_rate: null, k: 8, n: 20, by_event: [], series: [] },
      ] },
    ],
  } }));
  const recommendation = (spot: string, score: number) => ({
    feature: "c", kind: "utility", title: `Clear ${spot}`, line: `Clear ${spot}`, spot, agent: "sova", ability: "recon-bolt", side: "their_defence",
    score, k: 6, n: 10, rate: 0.6, league_k: 2, league_n: 10, league_rate: 0.2, use_today: true, watch: [], plan: `Sova casts Recon Bolt from ${spot}: hold your first peek.`,
  });
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.utility = [recommendation("A Main", 2), recommendation("B Main", 99)];
    data.today = [recommendation("A Site", 4)];
    data.operator.position_windows.t10 = { n: 10, spots: { "A Main": 3, "A Site": 5, "B Main": 8 } };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/teams/fake-bravo/other.json", (route) => route.fulfill({ json: {
    team: "Fake Bravo", map: "other", group: "vct", def_rounds: 20,
    utility: [recommendation("B Window", 3)], today: [],
    operator: { position_windows: { t10: { n: 10, spots: { "B Main": 4, "A Site": 9 } } } },
  } }));
  await page.addInitScript(() => {
    window.print = () => {
      const visible = [...document.querySelectorAll<HTMLElement>(".roster-card")]
        .filter((card) => getComputedStyle(card).display !== "none");
      document.body.dataset.printed = visible.map((card) => card.querySelector("h3")?.textContent).join(",");
      document.body.dataset.printHeader = getComputedStyle(document.querySelector<HTMLElement>(".topbar")!).display;
      document.body.dataset.printHabit = visible[0]?.querySelector(".player-habit h4")?.textContent ?? "";
    };
  });
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  await expect(page.locator('[data-action="view"][data-view="players"]')).toBeVisible();
  await expect(page.locator('[data-action="view"][data-view="players"]')).not.toHaveClass(/active/);
  await page.locator('[data-action="view"][data-view="players"]').click();
  const cards = page.locator(".roster-card");
  await expect(cards).toHaveCount(2);
  await expect(cards.first().locator(".roster-meta")).toHaveText("Cloud9 · Sova · Fakemapa");
  await expect(cards.first().locator('.roster-card-head .agent-badge[aria-hidden="true"]')).toHaveCount(1);
  await expect(cards.first().locator(".roster-card-head h3")).toHaveCSS("font-size", "30px");
  await expect(cards.first().locator(".player-lane")).toHaveAttribute("title", "Your lane · A · 6/10 attack rounds");
  await expect(cards.first().locator(".player-risk")).toHaveAttribute("title", "Their risk · Clear A Site · 6/10");
  await expect(cards.first().locator(".player-lane .player-rate")).toHaveText("60%");
  await expect(cards.first().locator(".player-risk .player-rate")).toHaveText("60%");
  await expect(cards.first().locator(".player-lane .player-bar i")).toHaveAttribute("style", "width:60%");
  await expect(cards.first().locator(".player-risk .player-bar i")).toHaveAttribute("style", "width:60%");
  await expect(cards.first()).toContainText("Sova casts Recon Bolt from A Site: hold your first peek.");
  await expect(page.locator(".shared-operator")).toContainText("A side in 8 of 10 Operator defence rounds where the holder was alive at 10 or 15 s after barriers drop · most often A Site · Fake One");
  await expect(page.locator(".shared-operator .ability-icon")).toHaveCSS("color", "rgb(255, 181, 71)");
  await expect(cards.first().locator(".player-brief-line .ability-icon").first()).toHaveCSS("color", "rgb(124, 200, 255)");
  await expect(cards.first()).not.toContainText("B Main");
  await cards.first().getByRole("button", { name: "Habits", exact: true }).click();
  await expect(cards.first().locator(".player-habit h4")).toHaveText("on Sova · Holds A Main on defence · 7/10 defence rounds with a position sample");
  await expect(cards.nth(1)).toContainText("Other · other map");
  await expect(cards.nth(1).locator(".player-risk")).toHaveAttribute("title", "Their risk · Clear B Window · 6/10 · Other");
  await expect(cards.nth(1)).toContainText("Sova casts Recon Bolt from B Window: hold your first peek.");
  await expect(page.locator(".shared-operator")).not.toContainText("B side");
  await expect(cards.nth(1)).not.toContainText("Attack-lane samples on Fakemapa: —.");
  await expect(cards.nth(1).locator(".player-lane .player-rate")).toHaveText("75%");
  await expect(cards.nth(1)).not.toContainText("Your habit · Holds B Main");
  await expect(cards.nth(1)).not.toContainText("league");
  await cards.nth(1).getByRole("button", { name: "Habits", exact: true }).click();
  await expect(cards.nth(1).locator(".player-habit")).toHaveCount(1);
  await expect(cards.nth(1).locator(".player-habits")).not.toContainText("select All maps to see other habits");
  await expect(cards.nth(1).locator(".player-habits")).not.toContainText("Dated history entries: 0");
  await expect(cards.nth(1).getByRole("button", { name: "All maps" })).toHaveAttribute("aria-pressed", "true");
  await cards.nth(1).getByRole("button", { name: "All maps" }).click();
  await expect(cards.nth(1).locator(".player-habit")).toHaveCount(0);
  await cards.nth(1).getByRole("button", { name: "All maps" }).click();
  await expect(cards.nth(1).locator(".player-habit h4")).toHaveText("on Jett · Holds B Main on defence · 8/20 defence rounds with a position sample · Other");
  await page.setViewportSize({ width: 1280, height: 720 });
  const widths = await page.evaluate(() => ({ viewport: window.innerWidth, document: document.documentElement.scrollWidth, body: document.body.scrollWidth }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.body).toBeLessThanOrEqual(widths.viewport);
  await page.emulateMedia({ media: "print" });
  await cards.nth(1).getByRole("button", { name: "Print player" }).click();
  await expect(page.locator("body")).toHaveAttribute("data-printed", "Fake Two");
  await expect(page.locator("body")).toHaveAttribute("data-print-header", "none");
  await expect(page.locator("body")).toHaveAttribute("data-print-habit", "on Jett · Holds B Main on defence · 8/20 defence rounds with a position sample · Other");
  await page.evaluate(() => {
    document.body.classList.add("printing-player");
    document.querySelectorAll(".roster-card")[1].classList.add("print-player-target");
  });
  const pdf = await page.pdf({ printBackground: true });
  expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
  await page.evaluate(() => {
    document.body.classList.remove("printing-player");
    document.querySelector(".print-player-target")?.classList.remove("print-player-target");
  });
  await page.emulateMedia({ media: "screen" });
  await expect(cards).toHaveCount(2);
});

test("shared Operator lines appear once while each player's lane has utility", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/shared-test.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/shared-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [
      { player: "Fake Varies", agents: [], lanes: { fakemapa: { site: "A", share: 0.29, n: 10 } }, habits: [] },
      { player: "Fake B", agents: [], lanes: { fakemapa: { site: "B", share: 0.6, n: 10 } }, habits: [] },
      ...["Fake One", "Fake Two"].map((player) => ({
        player, agents: [], lanes: { fakemapa: { site: "A", share: 0.6, n: 10 } }, habits: [],
      }))],
  } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.utility = [{ feature: "c", kind: "utility", title: "Fake utility", spot: "A Main", agent: "sova", ability: "recon-bolt", side: "their_defence", score: 2, k: 6, n: 10 }];
    data.today = [];
    data.operator.position_windows.t10 = { n: 20, spots: { "A Main": 8, "A Site": 3, "B Main": 7 } };
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  const cards = page.locator(".roster-card");
  await expect(page.locator(".shared-operator > .visually-hidden")).toHaveText("Their Operator · A side in 11 of 20 Operator defence rounds where the holder was alive at 10 or 15 s after barriers drop · most often A Main · Fake One, Fake Two");
  await expect(page.locator(".shared-operator-count strong")).toHaveText("11 of 20");
  for (const [width, height] of [[390, 844], [768, 800], [1280, 800], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const tab = (await page.locator('[data-action="view"].active').boundingBox())!;
    const content = (await page.locator(".shared-operator").boundingBox())!;
    expect(tab.y + tab.height <= content.y || content.y + content.height <= tab.y || tab.x + tab.width <= content.x || content.x + content.width <= tab.x).toBe(true);
    for (const card of (await cards.all()).slice(0, 2)) {
      expect(await card.evaluate((element) => [...element.querySelectorAll("*")].every((child) => child.getBoundingClientRect().right <= element.getBoundingClientRect().right + 1))).toBe(true);
    }
  }
  await expect(page.locator(".shared-operator")).not.toContainText("Fake Varies");
  await expect(page.locator(".shared-operator")).not.toContainText("B side");
  await expect(cards).toHaveCount(4);
  await expect(cards.locator("h3")).toHaveText(["Fake One", "Fake Two", "Fake B", "Fake Varies"]);
  await expect(cards.nth(2)).not.toContainText("Repeated opponent utility casts on lane B: 0 identified.");
  await expect(cards.nth(2).locator(".player-lane .player-rate")).toHaveText("60%");
  await expect(cards.nth(3)).toContainText("Lane varies on Fakemapa: each lane appears in less than 30% of attack rounds.");
  for (const card of await cards.all()) {
    await expect(card).not.toContainText("Their Operator");
    await expect(card).not.toContainText("Operator at A Main");
  }
  await expect(cards.nth(0).locator(".player-risk")).toHaveAttribute("title", /^Their risk ·/);
  await expect(cards.nth(1).locator(".player-risk")).toHaveAttribute("title", /^Their risk ·/);
});

test("the default team and map show readable measured player lines", async ({ page }) => {
  await page.goto("/");
  await page.locator('[data-action="view"][data-view="players"]').click();
  const cards = page.locator(".roster-card");
  await expect(cards.first()).toBeVisible();
  for (const label of ["Their risk", "Your lane"]) {
    expect(await cards.locator(`[title^="${label} ·"]`).count()).toBeGreaterThan(0);
  }
  await expect(page.locator(".shared-operator")).toHaveCount(1);
  await expect(cards.locator("p > strong", { hasText: "Their Operator" })).toHaveCount(0);
  for (const card of await cards.all()) {
    const button = card.getByRole("button", { name: "Habits", exact: true });
    if (await button.count()) {
      await button.click();
      await expect(card.locator(".player-habits")).not.toBeEmpty();
      for (const line of await card.locator(".player-habit h4").all()) {
        await expect(line).toContainText(/(?:defence|Defence).*\d+\/\d+/);
        await expect(line).not.toContainText(/·\s*(?:Strong|Lean|Changes often)\s*·/);
        await expect(line).toContainText(/^on /);
      }
    } else {
      await expect(card.locator(".player-status").filter({ hasText: "Repeated defence habits" })).toHaveCount(0);
    }
  }
});

test("lane labels reflect the entry share boundaries", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/lane-test.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/lane-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [0.29, 0.3, 0.49, 0.5].map((share) => ({
      player: `Fake ${share}`, agents: [], lanes: { fakemapa: { site: "A", share, n: 100 } }, habits: [],
    })),
  } }));
  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  const cards = page.locator(".roster-card");
  await expect(cards).toHaveCount(4);
  await expect(cards.locator("h3")).toHaveText(["Fake 0.3", "Fake 0.49", "Fake 0.5", "Fake 0.29"]);
  await expect(cards.nth(3).locator(".player-brief-line")).toHaveCount(0);
  for (const [index, percent] of [[0, 30], [1, 49]]) {
    await expect(cards.nth(index).locator(".changes-often")).toHaveAttribute("title", `Your lane · Most used lane · ${percent}% · A · ${percent}/100 attack rounds`);
  }
  await expect(cards.nth(2).locator(".player-lane")).toHaveAttribute("title", "Your lane · A · 50/100 attack rounds");
  await expect(cards.nth(2).locator(".changes-often")).toHaveCount(0);
});

test("Players is hidden for each Cloud9 roster team", async ({ page }) => {
  for (const team of ["cloud9", "cloud9-gc"]) {
    await page.goto(`/?data=fake&team=${team}&tab=players`);
    await expect(page.locator(".first-screen-grid, main > .detail-panel, .pool-page, .situations-page").first()).toBeVisible();
    await expect(page.locator('[data-action="view"][data-view="players"]')).toHaveCount(0);
  }
});

test("Players is hidden for self-scout and when the roster is unavailable", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/vct.json" };
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/players/vct.json", (route) => route.fulfill({ json: { group: "vct", team: "Cloud9", roster: [{ player: "Fake", agents: [], lanes: {}, habits: [] }] } }));
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.self_scout = true;
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  await expect(page.locator(".first-screen-grid, main > .detail-panel").first()).toBeVisible();
  await expect(page.locator('[data-action="view"][data-view="players"]')).toHaveCount(0);
  await page.unroute("**/data-fake/players/vct.json");
  await page.route("**/data-fake/players/vct.json", (route) => route.fulfill({ status: 404 }));
  await page.unroute("**/data-fake/teams/fake-bravo/fakemapa.json");
  await page.reload();
  await expect(page.locator(".first-screen-grid, main > .detail-panel").first()).toBeVisible();
  await expect(page.locator('[data-action="view"][data-view="players"]')).toHaveCount(0);
});

test("visible tabs contain no zero-result or missing-data lines", async ({ page }) => {
  for (const url of ["/", "/?team=swimtrek-blue&map=lotus", "/?team=nrg&map=lotus"]) {
    await page.goto(url);
    await expect(page.locator(".first-screen-grid, main > .detail-panel").first()).toBeVisible();
    for (let index = 0; index < await page.locator('[data-action="view"]').count(); index += 1) {
      await page.locator('[data-action="view"]').nth(index).click();
      for (const button of await page.getByRole("button", { name: "Habits", exact: true }).all()) {
        if (await button.isVisible() && await button.getAttribute("data-action") === "toggle-player-habits") await button.click();
      }
      const lines = (await page.locator("body").innerText()).split("\n");
      expect(lines.filter((line) => /:\s*0\b(?!\.\d)|\b0 identified|:\s*—/.test(line)), `${url} tab ${index}`).toEqual([]);
    }
  }
});