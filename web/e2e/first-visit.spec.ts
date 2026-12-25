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
