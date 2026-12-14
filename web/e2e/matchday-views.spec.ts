import { expect, test } from "@playwright/test";

test("analysis views use borderless surfaces and a large headline result", async ({ page }) => {
  await page.goto("/?team=flyquest-red&map=haven");
  const surfaces = ".today-card, .panel, .side-nav-item, .topbar-actions button, select, details, .today-actions button, .roster-card, .roster-card button, .habit-row, .operator-summary section, .operator-summary button";
  for (const tab of ["", "players", "habits"]) {
    if (tab) await page.locator(`.side-nav-item[data-view="${tab}"]`).click();
    const borders = await page.locator(surfaces).evaluateAll((nodes) => nodes.filter((node) => {
      const style = getComputedStyle(node);
      return node.getClientRects().length > 0 && node !== document.activeElement && [style.borderTopWidth, style.borderRightWidth, style.borderBottomWidth, style.borderLeftWidth].some((width) => parseFloat(width) > 0);
    }).map((node) => node.outerHTML.slice(0, 150)));
    expect(borders).toEqual([]);
  }
  await page.getByRole("button", { name: "About the numbers" }).click();
  const headline = page.locator("#about-dialog .headline-number").first();
  await expect(headline).toBeVisible();
  expect(parseFloat(await headline.evaluate((node) => getComputedStyle(node).fontSize))).toBeGreaterThanOrEqual(40);
});

test("About dialog has no punctuation-only text lines", async ({ page }) => {
  await page.route("**/data-fake/index.json", async (route) => {
    const response = await route.fetch();
    const index = await response.json();
    index.headline.vct.difference = 0.052;
    index.headline.vct.difference_interval = [0.01, 0.09];
    index.headline.gc.difference = 0.062;
    index.headline.gc.difference_interval = [0.02, 0.1];
    await route.fulfill({ response, json: index });
  });
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/?data=fake&team=fake-alpha");
    await page.getByRole("button", { name: "About the numbers" }).click();
    await expect(page.locator("#about-dialog .headline-context")).toHaveCount(2);
    const punctuationLines = await page.locator("#about-dialog").evaluate((dialog) => {
      const lines: string[] = [];
      for (const block of dialog.querySelectorAll("p, h2, h3, button")) {
        const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
        const blockLines: { middle: number; text: string }[] = [];
        while (walker.nextNode()) {
          const node = walker.currentNode;
          const parent = node.parentElement;
          if (!parent || getComputedStyle(parent).visibility !== "visible" || parent.getClientRects().length === 0) continue;
          const text = node.textContent ?? "";
          for (let index = 0; index < text.length; index += 1) {
            if (/\s/.test(text[index])) continue;
            const range = document.createRange();
            range.setStart(node, index);
            range.setEnd(node, index + 1);
            const rect = range.getBoundingClientRect();
            if (!rect.width || !rect.height) continue;
            const middle = (rect.top + rect.bottom) / 2;
            let line = blockLines.find((entry) => Math.abs(entry.middle - middle) < 2);
            if (!line) {
              line = { middle, text: "" };
              blockLines.push(line);
            }
            line.text += text[index];
          }
        }
        lines.push(...blockLines.map((line) => line.text).filter((text) => /^[,.;:]$/.test(text)));
      }
      return lines;
    });
    expect(punctuationLines, `viewport ${width}px`).toEqual([]);
  }
});

test("data loading failure shows the logo and retry action", async ({ page }) => {
  await page.route("**/data-fake/index.json", (route) => route.abort());
  await page.goto("/?data=fake");
  await expect(page.locator(".error-state .app-logo")).toBeVisible();
  await expect(page.locator(".error-state").getByRole("button", { name: "Retry" })).toBeVisible();
});

test("the first screen fits a narrow viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?team=flyquest-red&map=haven");
  await expect(page.locator(".today-card").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("feature navigation, pickers, weak marks and player badges follow matchday layout", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/?team=flyquest-red&map=haven&tab=players");
  const rail = page.locator(".side-nav");
  const panel = page.locator(".detail-panel");
  await expect(page.locator(".roster-card").first()).toBeVisible();
  expect((await rail.boundingBox())!.y - (await panel.boundingBox())!.y).toBeLessThanOrEqual(40);
  expect(await rail.evaluate((node) => getComputedStyle(node).position)).toBe("sticky");
  await page.evaluate((y) => window.scrollTo(0, y), (await panel.boundingBox())!.y + 100);
  await expect.poll(async () => Math.round((await rail.boundingBox())!.y)).toBe(24);
  const badges = page.locator(".roster-card").first().locator(".roster-card-head .agent-badge");
  expect(await badges.count()).toBeGreaterThan(0);
  expect((await badges.first().boundingBox())!.width).toBeGreaterThanOrEqual(44);
  await expect(page.locator(".roster-card").first()).toHaveCSS("padding", "20px");
  await expect(page.locator(".roster-card").first()).toHaveCSS("border-radius", "18px");
  expect(await page.locator(".roster-cards").evaluate((grid) => getComputedStyle(grid).gridTemplateColumns.split(" ").length)).toBe(1);
  await page.locator('.side-nav-item[data-view="today"]').click();
  const wideHeadline = page.locator('.today-card[data-card-location="today"] .today-line').first();
  const wideAgent = wideHeadline.locator("..").locator(".today-agent");
  expect(Math.abs((await wideAgent.boundingBox())!.y - (await wideHeadline.boundingBox())!.y)).toBeLessThan(20);
  const subject = page.locator('.today-card[data-card-location="today"] .today-title-row').first();
  expect(Math.abs((await subject.locator(".agent-badge").boundingBox())!.height - (await subject.locator(".ability-well").boundingBox())!.height)).toBeLessThanOrEqual(1);
  for (const chevron of await page.locator(".picker-chevron").all()) expect((await chevron.boundingBox())!.width).toBeGreaterThanOrEqual(14);
  expect(await page.locator(".picker-chevron").count()).toBe(2);
  await expect(page.locator('.side-nav-item[data-view="today"]')).toHaveAttribute("aria-current", "page");
  await page.goto("/?team=flyquest-red&map=haven&tab=weak_spots");
  await expect(page.locator('.tab-content .today-card[data-feature="f"] .ability-icon').first()).toBeVisible();
});

test("Use today cards fit their contents and key numbers stay near the heading", async ({ page }) => {
  for (const viewport of [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1280, height: 800 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/?team=flyquest-red&map=haven");
    await expect(page.locator(".today-card").first()).toBeVisible();
    const strip = (await page.locator(".kpi-strip").boundingBox())!;
    const heading = (await page.locator("#today-title").boundingBox())!;
    expect(heading.y - strip.y - strip.height, `${viewport.width}px`).toBeLessThan(48);
    if (viewport.width === 1440) {
      const gaps = await page.locator('.today-card[data-card-location="today"]').evaluateAll((cards) => cards.map((card) => {
        const children = [...card.children].filter((child) => child.getClientRects().length > 0);
        return card.getBoundingClientRect().bottom - Math.max(...children.map((child) => child.getBoundingClientRect().bottom));
      }));
      for (const gap of gaps) expect(gap).toBeLessThan(24);
    }
  }
});

test("the first Use today headline stays on one line at 1280px", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/?team=flyquest-red&map=haven");
  const headline = page.locator('.today-card[data-card-location="today"] .today-line').first();
  await expect(headline).toBeVisible();
  const dimensions = await headline.evaluate((node) => ({ height: node.getBoundingClientRect().height, lineHeight: parseFloat(getComputedStyle(node).lineHeight) }));
  expect(dimensions.height).toBeLessThan(1.6 * dimensions.lineHeight);
  for (const cardHeadline of await page.locator('.today-card[data-card-location="today"] .today-line').all()) {
    const size = await cardHeadline.evaluate((node) => ({ height: node.getBoundingClientRect().height, lineHeight: parseFloat(getComputedStyle(node).lineHeight) }));
    expect(size.height).toBeLessThan(1.6 * size.lineHeight);
  }
  const agent = headline.locator("..").locator(".today-agent");
  expect((await agent.boundingBox())!.y).toBeGreaterThan((await headline.boundingBox())!.y);
  await expect(agent).toHaveCSS("font-size", "14px");
  await expect(agent).toHaveCSS("color", "rgba(244, 244, 246, 0.4)");
  await page.setViewportSize({ width: 1000, height: 800 });
  await page.locator('.side-nav-item[data-view="players"]').click();
  expect((await page.locator(".detail-panel").boundingBox())!.width).toBeLessThan(1000);
  expect(await page.locator(".roster-cards").evaluate((grid) => getComputedStyle(grid).gridTemplateColumns.split(" ").length)).toBe(1);
});

test("secondary small text meets contrast on the lightest dark surface", async ({ page }) => {
  await page.goto("/?view=brief");
  const color = await page.locator(".brief-evidence").first().evaluate((node) => getComputedStyle(node).color);
  const values = color.match(/[\d.]+/g)!.map(Number);
  const background = [33, 33, 37];
  const luminances = [background, background.map((channel, index) => channel * (1 - values[3]) + values[index] * values[3])].map((rgb) => {
    const linear = rgb.map((channel) => channel / 255).map((channel) => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  });
  expect((luminances[1] + 0.05) / (luminances[0] + 0.05)).toBeGreaterThanOrEqual(4.5);
});

for (const viewport of [{ width: 1440, height: 900 }, { width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test(`views fit and text is not clipped at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/?team=flyquest-red&map=haven");
    await expect(page.locator(".today-card").first()).toBeVisible();
    const tabs = await page.locator('.side-nav-item[data-action="view"]').count();
    for (let index = 0; index <= tabs; index += 1) {
      if (index < tabs) await page.locator('.side-nav-item[data-action="view"]').nth(index).click();
      else await page.goto("/?team=flyquest-red&map=haven&view=brief");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
      const clipped = await page.locator(".today-line, .recommendation-plan, .player-brief-line, .brief-card h3, .brief-card p, .brief-notice, .brief-legend").evaluateAll((nodes) => nodes.filter((node) => {
        const style = getComputedStyle(node);
        return node.getClientRects().length > 0 && ((style.overflowX !== "visible" && node.scrollWidth > node.clientWidth + 1) || (style.overflowY !== "visible" && node.scrollHeight > node.clientHeight + 1));
      }).map((node) => node.className));
      expect(clipped).toEqual([]);
      const faintMeta = await page.locator("body *").evaluateAll((nodes) => nodes.filter((node) => {
        const style = getComputedStyle(node);
        return !node.closest(".visually-hidden, .kpi-strip, .side-nav") && node.getClientRects().length > 0 && node.childNodes.length > 0 && [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim()) && parseFloat(style.fontSize) < 14 && style.color === "rgba(244, 244, 246, 0.4)";
      }).map((node) => `${node.tagName}.${node.className} in ${node.parentElement?.className}`));
      expect(faintMeta.filter((entry) => !/^P\.(?:roster-meta|player-metric-meta|player-brief-line player-rounds|player-status) in /.test(entry))).toEqual([]);
      for (const meta of await page.locator(".roster-meta, .player-metric-meta, .player-rounds, .player-status").all()) await expect(meta).toHaveCSS("font-size", "13px");
    }
  });
}

for (const viewport of [{ width: 1440, height: 900 }, { width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test(`high-DPI views do not overflow or overlap at ${viewport.width}px`, async ({ browser, baseURL }) => {
    const context = await browser.newContext({ baseURL, viewport, deviceScaleFactor: 2 });
    const page = await context.newPage();
    for (const view of ["", "&tab=players", "&view=brief"]) {
      await page.goto(`/?team=flyquest-red&map=haven${view}`);
      await expect(page.locator(view.includes("brief") ? ".brief-card" : view.includes("players") ? ".roster-card" : ".today-card").first()).toBeVisible();
      if (view.includes("brief")) {
        const badge = page.locator(".brief-card-heading .agent-badge").first();
        await expect(badge).toHaveCSS("width", "36px");
        await expect(badge).toHaveCSS("font-size", "14px");
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
      const overlaps = await page.locator(".today-title-row").evaluateAll((rows) => rows.flatMap((row) => {
        const title = row.querySelector(".today-line")?.getBoundingClientRect();
        const agent = row.querySelector(".today-agent")?.getBoundingClientRect();
        return title && agent && title.left < agent.right - 1 && agent.left < title.right - 1 && title.top < agent.bottom - 1 && agent.top < title.bottom - 1 ? [row.textContent] : [];
      }));
      expect(overlaps).toEqual([]);
      const clipped = await page.locator(".today-line, .recommendation-plan, .roster-card-head, .player-brief-line, .brief-card-heading, .brief-card p").evaluateAll((nodes) => nodes.filter((node) => {
        const style = getComputedStyle(node);
        return node.getClientRects().length > 0 && ((style.overflowX !== "visible" && node.scrollWidth > node.clientWidth + 1) || (style.overflowY !== "visible" && node.scrollHeight > node.clientHeight + 1));
      }).map((node) => node.className));
      expect(clipped).toEqual([]);
    }
    await context.close();
  });
}