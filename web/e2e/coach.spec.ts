import { expect, test, type Page } from "@playwright/test";

const fakeCard = (title: string, kind: string, feature: string, score: number, extra: Record<string, unknown> = {}) => ({
  feature,
  kind,
  title,
  headline: title,
  line: "Fake-only aggregate read",
  detail: "Fake-only aggregate detail.",
  side: "their_defence",
  use_today: true,
  k: 8,
  n: 10,
  rate: 0.8,
  league_k: 2,
  league_n: 10,
  league_rate: 0.2,
  score,
  watch: [],
  layer: { grid: 1, cells: [], spot: null, site: null },
  ...extra,
});

async function installFakeCoachCards(page: Page): Promise<void> {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const recon = fakeCard("Fake recon read", "utility", "c", 3, { ability: "recon-bolt", window: "0-20" });
    const trap = fakeCard("Fake trap read", "weak_spot", "f", 2, { ability: "trapwire", window: "20-40" });
    const suppress = fakeCard("Fake suppress read", "attack_plan", "p_att", 1, { ability: "zero-point" });
    data.today = [recon, trap, suppress];
    data.utility = [recon];
    data.weak_spots = [trap];
    data.attack_plan = [suppress];
    data.habit_items = [];
    await route.fulfill({ response, json: data });
  });
}

const visibleTitles = async (page: Page): Promise<string[]> => page.locator(".today-section .today-card .today-line").allTextContents();

test("coach ratings personalize Use today, reset and import restore order, and prevent horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await installFakeCoachCards(page);
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  const originalOrder = await visibleTitles(page);
  expect(originalOrder).toEqual(["Fake recon read", "Fake trap read", "Fake suppress read"]);
  const firstRate = page.locator(".today-section .today-card").first().getByRole("button", { name: "Rate, pin or note" });
  await expect(firstRate).toHaveText("Rate · Pin");
  await expect(firstRate).toHaveAttribute("aria-expanded", "false");
  await firstRate.focus();
  await page.keyboard.press("Enter");
  await expect(firstRate).toHaveAttribute("aria-expanded", "true");
  for (const word of ["Useful", "Not useful", "Know it", "Pin", "Note"]) {
    await expect(page.locator(".today-section .today-card").first().getByText(word, { exact: true })).toBeVisible();
  }
  await page.locator(".today-section .today-card").nth(2).locator(".today-line").click();
  await expect(page.locator(".today-section .today-card").nth(2).getByText("On map", { exact: true })).toBeVisible();

  await page.locator(".today-section .today-card").filter({ hasText: "Fake recon read" }).getByRole("button", { name: "Not useful", exact: true }).click();
  await expect(page.locator(".today-section .today-card").filter({ hasText: "Fake recon read" }).locator(".coach-mark")).toHaveAttribute("aria-label", "Rated");
  await page.locator(".today-section .today-card").filter({ hasText: "Fake trap read" }).getByRole("button", { name: "Rate, pin or note" }).click();
  await page.locator(".today-section .today-card").filter({ hasText: "Fake trap read" }).getByRole("button", { name: "Useful", exact: true }).click();
  await page.locator(".today-section .today-card").filter({ hasText: "Fake suppress read" }).getByRole("button", { name: "Rate, pin or note" }).click();
  await page.locator(".today-section .today-card").filter({ hasText: "Fake suppress read" }).getByRole("button", { name: "Already know", exact: true }).click();
  const ratedOrder = await visibleTitles(page);
  expect(ratedOrder).not.toEqual(originalOrder);
  await expect(page.locator(".today-section .today-card").first().getByText("On map", { exact: true })).toBeVisible();
  await expect(page.locator(".coach-reason").first()).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Coach", exact: true }).click();
  await page.getByRole("button", { name: "Export" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("tested-reads-coach-v1.json");
  const downloadPath = await download.path();
  expect(downloadPath).toBeTruthy();

  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Reset" }).click();
  await expect.poll(() => visibleTitles(page)).toEqual(originalOrder);

  const fileChooserPromise = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Import", exact: true }).click();
  const fileChooser = await fileChooserPromise;
  await fileChooser.setFiles(downloadPath!);
  await expect.poll(() => visibleTitles(page)).toEqual(ratedOrder);
  await expect(page.locator(".coach-reason").first()).toBeVisible();

  const invalidFileChooserPromise = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Import", exact: true }).click();
  const invalidFileChooser = await invalidFileChooserPromise;
  await invalidFileChooser.setFiles({ name: "invalid.json", mimeType: "application/json", buffer: Buffer.from("{") });
  await expect(page.getByRole("status")).toHaveText("Import failed: not a Tested Reads coach file");
  await expect.poll(() => visibleTitles(page)).toEqual(ratedOrder);

  const horizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(horizontalOverflow).toBe(false);
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileRate = page.locator(".today-section .today-card").first().getByRole("button", { name: "Rate, pin or note" });
  if (await mobileRate.getAttribute("aria-expanded") === "false") await mobileRate.click();
  for (const word of ["Useful", "Not useful", "Know it", "Pin", "Note"]) {
    await expect(page.locator(".today-section .today-card").first().getByText(word, { exact: true })).toBeVisible();
  }
  const heights = await page.locator(".today-section .today-card").first().locator(".coach-icon-button").evaluateAll((buttons) => buttons.map((button) => button.getBoundingClientRect().height));
  expect(new Set(heights).size).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
});

test("example profiles change validated Use today reads and reset restores the export", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const neutral = fakeCard("Fake neutral", "utility", "c", 1.05, { validated: true });
    const trap = fakeCard("Fake trap", "utility", "c", 1, { validated: true, ability: "trapwire", window: "20-40" });
    const recon = fakeCard("Fake recon", "utility", "c", 0.95, { validated: true, ability: "recon-bolt", window: "0-20" });
    const extra = fakeCard("Fake extra recon", "utility", "c", 1, { validated: true, ability: "owl-drone", window: "0-20" });
    data.today = [neutral, trap, recon];
    data.utility = [neutral, trap, recon, extra];
    data.weak_spots = [];
    data.attack_plan = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  const original = await visibleTitles(page);
  expect(original).toEqual(["Fake neutral", "Fake trap", "Fake recon"]);
  await page.getByRole("button", { name: "Coach", exact: true }).click();
  for (const preset of ["Info-first", "Trap-first"]) {
    await page.getByRole("button", { name: preset, exact: true }).click();
    await expect(page.getByText("Example profile", { exact: true })).toBeVisible();
    await expect.poll(() => visibleTitles(page)).not.toEqual(original);
    page.once("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: "Reset", exact: true }).click();
    await expect.poll(() => visibleTitles(page)).toEqual(original);
  }
});

test("the demo team-map navigation brings in a fake read and draws the first card", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const index = await response.json();
    const team = index.groups.vct.find((entry: { slug: string }) => entry.slug === "fake-bravo");
    team.slug = "swimtrek-blue";
    team.team = "Swimtrek Blue";
    team.maps[0].map = "lotus";
    await route.fulfill({ response, json: index });
  });
  await page.route("**/data-fake/maps/lotus.json", async (route) => {
    await route.fulfill({ response: await route.fetch({ url: route.request().url().replace("lotus.json", "fakemapa.json") }) });
  });
  await page.route("**/data-fake/teams/swimtrek-blue/lotus.json", async (route) => {
    const response = await route.fetch({ url: route.request().url().replace("swimtrek-blue/lotus.json", "fake-bravo/fakemapa.json") });
    const data = await response.json();
    const first = fakeCard("Fake first read", "utility", "c", 3);
    const second = fakeCard("Fake second read", "weak_spot", "f", 2);
    const third = fakeCard("Fake third read", "attack_plan", "p_att", 1);
    const alternative = fakeCard("Fake trap alternative", "weak_spot", "f", 2.5, { ability: "trapwire", use_today: false });
    data.team = "Swimtrek Blue";
    data.map = "lotus";
    data.today = [first, second, third];
    data.utility = [first];
    data.weak_spots = [second, alternative];
    data.attack_plan = [third];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=swimtrek-blue&map=lotus");
  await expect(page.getByRole("heading", { name: "Use today" })).toBeVisible();
  const before = await visibleTitles(page);
  await page.getByRole("button", { name: "Coach", exact: true }).click();
  await page.getByRole("button", { name: "Trap-first", exact: true }).click();
  await expect.poll(async () => (await visibleTitles(page)).some((title) => !before.includes(title))).toBe(true);
  await expect(page.locator(".today-section .today-card").first().getByText("On map", { exact: true })).toBeVisible();
});

test("Trap-first explains incoming and displaced reads in the FlyQuest Red Pearl demo", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const team = data.groups.vct.find((entry: { slug: string }) => entry.slug === "fake-bravo");
    team.slug = "flyquest-red";
    team.team = "FlyQuest Red";
    team.maps = [{ map: "pearl" }];
    await route.fulfill({ response, json: data });
  });
  await page.route("**/data-fake/maps/pearl.json", async (route) => {
    const response = await page.request.get("/data-fake/maps/fakemapa.json");
    await route.fulfill({ response });
  });
  await page.route("**/data-fake/teams/flyquest-red/pearl.json", async (route) => {
    const response = await page.request.get("/data-fake/teams/fake-bravo/fakemapa.json");
    const data = await response.json();
    const first = fakeCard("Fake first trap", "utility", "c", 1.2, { ability: "nanoswarm" });
    const second = fakeCard("Fake second trap", "utility", "c", 1.1, { ability: "alarmbot" });
    const info = fakeCard("Fake info read", "utility", "c", 1, { ability: "haunt", spot: "A Main", headline: "Cast from A Main · Haunt", layer: { name: "Cast from A Main · Haunt", grid: 1, cells: [], spot: { name: "A Main", u: 0.5, v: 0.5 }, site: null } });
    const turret = fakeCard("B Hall · Turret", "utility", "c", 0.9, { ability: "turret" });
    data.team = "FlyQuest Red";
    data.map = "pearl";
    data.today = [first, second, info];
    data.utility = [first, second, info, turret];
    data.weak_spots = [];
    data.attack_plan = [];
    await route.fulfill({ json: data });
  });
  await page.goto("/?data=fake&team=flyquest-red&map=pearl");
  await expect(page.locator(".today-section .today-card")).toHaveCount(3);
  const before = await visibleTitles(page);
  await page.getByRole("button", { name: "Coach", exact: true }).click();
  await page.getByRole("button", { name: "Trap-first", exact: true }).click();
  const incoming = page.locator(".today-section .today-card").filter({ hasText: "B Hall · Turret" });
  await expect(incoming).toHaveCount(1);
  await expect(incoming.locator(".coach-reason")).toContainText("New in Use today");
  for (const card of await page.locator(".today-section .today-card").all()) await expect(card.locator(".coach-reason")).not.toBeEmpty();
  const after = await visibleTitles(page);
  const displaced = before.filter((title) => !after.includes(title));
  expect(displaced.length).toBeGreaterThan(0);
  for (const title of displaced) await expect(page.locator(".moved-out")).toContainText(title);
  await expect(page.locator(".moved-out")).toContainText("profile weights");
  await expect(page.locator(".moved-out")).toContainText("Moved out of Use today: Haunt cast from A Main");
  expect(await page.locator("body").innerText()).not.toMatch(/Cast from .+ · /);
  await page.getByRole("button", { name: "Info-first", exact: true }).click();
  await expect(incoming).toHaveCount(0);
  await page.getByRole("button", { name: "Trap-first", exact: true }).click();
  await expect(incoming.locator(".coach-reason")).toContainText("New in Use today · your profile weights");
  await page.getByRole("button", { name: "Info-first", exact: true }).click();
  await page.goto("/?data=fake&team=flyquest-red&map=pearl&view=brief");
  await expect(page.getByRole("heading", { name: "Strongest signals" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Haunt cast from A Main" })).toBeVisible();
  expect(await page.locator("body").innerText()).not.toMatch(/Cast from .+ · /);
});

test("first-visit prep choice changes the default analysis tab", async ({ page }) => {
  await installFakeCoachCards(page);
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByRole("heading", { name: "What do you prep first?" })).toBeVisible();
  await page.locator(".coach-question").getByRole("button", { name: "Attack plans" }).click();
  await expect(page.locator('.tab-button[data-tab="attack_plan"]')).toHaveClass(/active/);
  await expect(page.getByRole("heading", { name: "What do you prep first?" })).toHaveCount(0);
});

test("unavailable localStorage keeps ratings in memory and shows the fallback notice", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get: () => { throw new Error("localStorage unavailable"); },
    });
  });
  await installFakeCoachCards(page);
  await page.goto("/?data=fake&team=fake-bravo");
  await expect(page.getByText("Ratings are kept for this visit only")).toBeVisible();
  await page.locator(".today-section .today-card").first().getByRole("button", { name: "Rate, pin or note" }).click();
  await page.locator(".today-section .today-card").first().getByRole("button", { name: "Useful", exact: true }).click();
  await expect(page.locator(".today-section .today-card").first().getByRole("button", { name: "Useful", exact: true }))
    .toHaveAttribute("aria-pressed", "true");
});