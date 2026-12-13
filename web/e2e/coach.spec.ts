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

  await page.locator(".today-section .today-card").filter({ hasText: "Fake recon read" }).getByRole("button", { name: "Not useful", exact: true }).click();
  await page.locator(".today-section .today-card").filter({ hasText: "Fake trap read" }).getByRole("button", { name: "Useful", exact: true }).click();
  await page.locator(".today-section .today-card").filter({ hasText: "Fake suppress read" }).getByRole("button", { name: "Already know", exact: true }).click();
  const ratedOrder = await visibleTitles(page);
  expect(ratedOrder).not.toEqual(originalOrder);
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
  await page.locator(".today-section .today-card").first().getByRole("button", { name: "Useful", exact: true }).click();
  await expect(page.locator(".today-section .today-card").first().getByRole("button", { name: "Useful", exact: true }))
    .toHaveAttribute("aria-pressed", "true");
});