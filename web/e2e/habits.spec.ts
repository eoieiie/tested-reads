import { expect, test } from "@playwright/test";

test("Operator positions are ordered by count and alphabetically for ties in every window", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.operator.position_windows = {
      t10: { n: 10, spots: { "C Main": 2, "B Site": 5, "A Site": 5 } },
      t30: { n: 8, spots: { "A Main": 1, "B Main": 6 } },
    };
    data.operator.holders = [{ player: "Fake Holder", agent: "jett", rounds: 5 }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&tab=habits");
  await page.locator('[data-action="habit-view"][data-view="operator"]').click();
  await expect(page.locator('.operator-holders .agent-badge[aria-hidden="true"]')).toHaveCount(1);
  await expect(page.locator(".operator-holders")).toContainText("Jett");
  const windows = page.locator(".operator-window-grid section");
  await expect(windows.nth(0).locator("li")).toHaveText(["A Site 5/10", "B Site 5/10", "C Main 2/10"]);
  await expect(windows.nth(1).locator("li")).toHaveText(["B Main 6/8", "A Main 1/8"]);
});

test("player habit history and goals persist, reset, and round-trip", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.players = { vct: "players/habit-test.json" };
    await route.fulfill({ response, json: data });
  });
  const first = { date: "2026-01-02T00:00:00Z", event: "Fake Stage 1", k: 20, n: 30 };
  const second = { date: "2026-02-02T00:00:00Z", event: "Fake Stage 2", k: 25, n: 30 };
  const fakeHabit = {
    key: "fake-habit", map: "fakemapa", agent: "Sova", zone: "A Main", label: "Strong", league_rate: 0.3,
    k: 45, n: 60, series: [second, first], by_event: [second, first].map(({ event, k, n }) => ({ event, k, n })),
  };
  await page.route("**/data-fake/players/habit-test.json", (route) => route.fulfill({ json: {
    group: "vct", team: "Cloud9", roster: [{ player: "Fake One", agents: ["Sova"], lanes: {}, habits: [
      fakeHabit, { ...fakeHabit, key: "small-fake", n: 7, label: "Too few rounds" },
      { ...fakeHabit, key: "other-map", map: "other", zone: "B Main" },
    ] }],
  } }));

  await page.goto("/?data=fake&team=fake-bravo&tab=players");
  const player = page.locator(".roster-card").first();
  await player.getByRole("button", { name: "Habits", exact: true }).click();
  const habit = player.locator(".player-habit").first();
  await expect(player.locator(".player-habit")).toHaveCount(1);
  await expect(player.locator(".player-habits")).not.toContainText("B Main");
  await player.getByRole("button", { name: "All maps" }).click();
  await expect(player.locator(".player-habit")).toHaveCount(2);
  await player.getByRole("button", { name: "All maps" }).click();
  await expect(player).not.toContainText("Too few rounds");
  await expect(habit.locator(".habit-event-name")).toHaveText(["Fake Stage 1", "Fake Stage 2"]);
  await expect(habit.locator(".habit-total")).toHaveText("45/60 · 75%");
  expect(await habit.locator(".habit-bar span").first().evaluate((bar) => parseFloat((bar as HTMLElement).style.width))).toBeCloseTo(100 * 20 / 30);
  await habit.locator("input[type=range]").fill("0");
  await expect(habit.locator(".habit-total")).toHaveText("20/30 · 67%");
  await habit.locator("input[type=range]").fill("1");
  const nextMatchDay = "2026-02-03";
  await expect(habit.getByLabel("Goal start")).toHaveValue(nextMatchDay);
  await habit.getByLabel("Goal start").fill("2026-02-02");
  await habit.getByRole("button", { name: "Change this habit" }).click();
  await expect(habit.locator(".habit-comparison")).toContainText("Before 2026-02-02");
  await expect(habit.locator(".habit-comparison")).toContainText("From 2026-02-02");
  await expect(habit.locator(".habit-comparison strong")).toHaveText(["20/30 · 67%", "25/30 · 83%"]);
  await habit.locator("input[type=range]").fill("0");
  await expect(habit.locator(".habit-comparison strong")).toHaveText(["20/30 · 67%", "0/0 · —"]);

  await page.reload();
  await player.getByRole("button", { name: "Habits", exact: true }).click();
  await expect(habit.getByRole("button", { name: "Remove goal" })).toBeVisible();
  await expect(habit.locator(".habit-comparison strong")).toHaveText(["20/30 · 67%", "25/30 · 83%"]);
  await page.getByRole("button", { name: "Coach", exact: true }).click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export" }).click();
  const download = await downloadPromise;
  const stream = await download.createReadStream();
  const chunks: Buffer[] = [];
  for await (const chunk of stream!) chunks.push(Buffer.from(chunk));
  const exported = Buffer.concat(chunks);
  expect(JSON.parse(exported.toString()).goals).toEqual([expect.objectContaining({ player: "Fake One", habit_key: "fake-habit", target_date: "2026-02-02", created_at: expect.any(String) })]);

  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(habit.getByRole("button", { name: "Change this habit" })).toBeVisible();
  await expect(habit.locator(".habit-comparison")).toHaveCount(0);
  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await (await chooserPromise).setFiles({ name: "coach.json", mimeType: "application/json", buffer: exported });
  await expect(habit.getByRole("button", { name: "Remove goal" })).toBeVisible();
  await expect(habit.locator(".habit-comparison strong")).toHaveText(["20/30 · 67%", "25/30 · 83%"]);
  const widths = await page.evaluate(() => ({ viewport: window.innerWidth, document: document.documentElement.scrollWidth, body: document.body.scrollWidth }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.body).toBeLessThanOrEqual(widths.viewport);
  await habit.getByRole("button", { name: "Remove goal" }).click();
  await expect(habit.getByRole("button", { name: "Change this habit" })).toBeVisible();
  await expect(habit.getByLabel("Goal start")).toHaveValue(nextMatchDay);
});

test("opponent habits default to the selected map and reveal other maps on request", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.groups.vct.find((team: { slug: string }) => team.slug === "fake-bravo").maps.push({ map: "other" });
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/teams/fake-bravo/other.json", async (route) => {
    const response = await page.request.get("/data-fake/teams/fake-bravo/fakemapa.json");
    const data = await response.json();
    data.map = "other";
    data.habits = [{ player: "Other Map Player", agent: "Sova", zone: "Recon Bolt at B Main", map: "other", k: 7, n: 10, share: 0.7, label: "Strong", held_k: 5, held_n: 8, vs_league_pp: 10 }];
    await route.fulfill({ json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa&tab=habits");
  const panel = page.locator(".tab-content");
  await expect(panel.getByRole("button", { name: "All maps" })).toHaveAttribute("aria-pressed", "false");
  await expect(panel).not.toContainText("Other Map Player");
  await panel.getByRole("button", { name: "All maps" }).click();
  await expect(panel).toContainText("Other Map Player");
  await expect(panel.locator(".habit-row").filter({ hasText: "Other Map Player" }).locator(".ability-icon")).toHaveCount(1);
  await expect(panel.locator(".habit-row").filter({ hasText: "Other Map Player" }).locator(".agent-badge")).toHaveCount(1);
  await expect(panel).toContainText("Other");
  await panel.getByRole("button", { name: "All maps" }).click();
  await expect(panel).not.toContainText("Other Map Player");
});