import { expect, test } from "@playwright/test";

test("match test and evidence lead to a focused brief and back", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?team=flyquest-red&map=haven");
  const first = page.locator(".today-card").first();
  await expect(first.locator(".metric-value").first()).toHaveText("48 of 76");
  await expect(first.locator(".metric-label").first()).toHaveText("defence rounds with an early Turret");
  await expect(page.locator(".kpi-strip")).toContainText("match test ·");
  await expect(page.locator(".kpi-strip")).toContainText("2,308 rounds");
  const link = page.locator(".today-test-link");
  await expect(link).toContainText("Match test of the Use today reads");
  await expect(link).toContainText("53.3% vs league 23.0%, 52 of 70");
  expect(await link.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  await first.getByRole("button", { name: "Rounds to watch" }).click();
  const panel = page.locator(".today-section > .watch-panel");
  const open = panel.getByRole("button", { name: "Open in player brief" });
  await expect(open).toBeVisible();
  expect(await open.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  await open.click();
  await expect(page).toHaveURL(/view=brief/);
  await expect(page).toHaveURL(/item=/);
  const focused = page.locator(".brief-card-focus");
  await expect(focused).toContainText("C Garage");
  await expect(focused).toContainText("From Rounds to watch");
  await expect(focused.locator(".brief-habit-label")).toHaveText("Habit rate");
  await expect(focused).toHaveCSS("border-left-width", "0px");
  await page.getByRole("button", { name: "Back to Use today" }).click();
  await expect(page).not.toHaveURL(/view=brief/);
  await expect(page).toHaveURL(/watch=1/);
  await expect(page.locator(".today-section > .watch-panel")).toBeVisible();
  await page.locator(".today-section > .watch-panel [data-action='close-watch']").click();
  await expect(page).not.toHaveURL(/watch=1/);
  await page.reload();
  await expect(page.locator(".today-section > .watch-panel")).toHaveCount(0);
});

test("an unknown brief item does not focus a card", async ({ page }) => {
  await page.goto("/?view=brief&team=flyquest-red&map=haven&item=unknown");
  await expect(page.locator(".brief-card").first()).toBeVisible();
  await expect(page.locator(".brief-card-focus")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Back to Use today" })).toHaveCount(0);
});

test("the evidence-to-brief path keeps the fake data source", async ({ page }) => {
  await page.route("**/data-fake/teams/fake-bravo/fakemapa.json", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.today = [{
      feature: "c", kind: "utility", title: "Fake utility", spot: "Fake Site", ability: "turret",
      plan: "Clear the setup.", use_today: true, k: 8, n: 10, rate: 0.8, league_rate: 0.2, score: 3,
      watch: [{ opponent: "Fake opponent", event: "Fake event", date: "2026-01-01", map_number: 1, round_number: 4 }],
    }];
    data.utility = data.today;
    await route.fulfill({ response, json: data });
  });
  await page.goto("/?data=fake&team=fake-bravo&map=fakemapa");
  await page.locator(".today-card").first().getByRole("button", { name: "Rounds to watch" }).click();
  await page.getByRole("button", { name: "Open in player brief" }).click();
  await expect(page).toHaveURL(/data=fake/);
  await expect(page.locator(".brief-card-focus")).toBeVisible();
  await page.getByRole("button", { name: "Back to Use today" }).click();
  await expect(page).toHaveURL(/data=fake/);
  await expect(page.locator(".today-section > .watch-panel")).toBeVisible();
});