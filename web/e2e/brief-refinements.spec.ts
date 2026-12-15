import { expect, test } from "@playwright/test";

for (const viewport of [
  { width: 1440, height: 900, deviceScaleFactor: 1 },
  { width: 1440, height: 900, deviceScaleFactor: 2 },
  { width: 1280, height: 800, deviceScaleFactor: 1 },
  { width: 1280, height: 800, deviceScaleFactor: 2 },
  { width: 390, height: 844, deviceScaleFactor: 1 },
]) {
  test.describe(`${viewport.width}x${viewport.height} dpr ${viewport.deviceScaleFactor}`, () => {
    test.use({ viewport: { width: viewport.width, height: viewport.height }, deviceScaleFactor: viewport.deviceScaleFactor });

    test("today cards and brief fit without clipping", async ({ page }) => {
      await page.goto("/?team=flyquest-red&map=haven");
      const cards = page.locator(".today-section .today-card");
      await expect(cards).toHaveCount(2);
      const boxes = await cards.evaluateAll((nodes) => nodes.map((card) => {
        const above = Array.from(card.querySelectorAll(".today-also")).at(-1) ?? card.querySelector(".recommendation-plan")!;
        const count = card.querySelector(".metric-count")!.getBoundingClientRect();
        const action = card.querySelector(".today-actions")!.getBoundingClientRect();
        const box = card.getBoundingClientRect();
        return { gap: count.top - above.getBoundingClientRect().bottom, actionTop: action.top, top: box.top, bottomGap: box.bottom - action.bottom, left: box.left, right: box.right };
      }));
      for (const box of boxes) {
        expect(box.gap).toBeGreaterThanOrEqual(0);
        expect(box.gap).toBeLessThanOrEqual(24);
        expect(box.bottomGap).toBeGreaterThanOrEqual(0);
        expect(box.bottomGap).toBeLessThanOrEqual(28);
        expect(box.left).toBeGreaterThanOrEqual(0);
        expect(box.right).toBeLessThanOrEqual(viewport.width);
      }
      if (viewport.width > 700) expect(Math.min(...boxes.map((box) => box.actionTop - box.top))).toBeGreaterThanOrEqual(0);
      await page.goto("/?view=brief&team=flyquest-red&map=haven");
      await expect(page.locator(".brief-card")).toHaveCount(2);
      await expect(page.locator(".brief-stat").first()).toHaveText("Habit rate 63% vs league 20% · 48 of 76 defence rounds with an early Turret · 6 of 7 matches");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
      const layout = await page.locator(".brief-layout").evaluate((element) => ({ columns: getComputedStyle(element).gridTemplateColumns.split(" ").length }));
      if (viewport.width === 390) expect(layout.columns).toBe(1);
      if (viewport.width === 1440) {
        const map = (await page.locator("#brief-map").boundingBox())!;
        expect(Math.abs(map.width - map.height)).toBeLessThanOrEqual(2);
      }
    });
  });
}

for (const [team, map, reads] of [["flyquest-red", "haven", 2], ["swimtrek-blue", "lotus", 3], ["sen-otters", "pearl", 3], ["swimtrek-blue", "ascent", 1], ["himmers", "abyss", 0]] as const) {
  test(`print stat lines and square map: ${team} ${map}`, async ({ page }) => {
    await page.setViewportSize({ width: 1123, height: 794 });
    await page.goto(`/?view=brief&team=${team}&map=${map}`);
    await expect(page.locator(".brief-page")).toBeVisible();
    await expect(page.locator(".brief-card")).toHaveCount(reads);
    await page.emulateMedia({ media: "print" });
    await page.reload();
    await expect(page.locator(".brief-page")).toBeVisible();
    const mapBox = (await page.locator("#brief-map-print").boundingBox())!;
    const column = (await page.locator(".brief-map").boundingBox())!;
    expect(Math.abs(mapBox.width - mapBox.height)).toBeLessThanOrEqual(2);
    expect(mapBox.width).toBeGreaterThanOrEqual(column.width * 0.95);
    await expect.poll(() => page.locator("#brief-map-print").evaluate((canvas: HTMLCanvasElement) => [canvas.width > 1, canvas.width === canvas.height])).toEqual([true, true]);
    const cards = page.locator(".brief-card");
    for (const card of await cards.all()) {
      const rate = (await card.locator(".brief-rate").boundingBox())!;
      const comparison = (await card.locator(".brief-comparison").boundingBox())!;
      const count = (await card.locator(".brief-count").boundingBox())!;
      const cardBox = (await card.boundingBox())!;
      const rateLine = (await card.locator(".brief-rate-line").boundingBox())!;
      expect(rateLine.x + rateLine.width).toBeLessThanOrEqual(cardBox.x + cardBox.width);
      expect(Math.abs(rate.y + rate.height - comparison.y - comparison.height)).toBeLessThanOrEqual(6);
      expect(count.y).toBeGreaterThanOrEqual(rate.y + rate.height - 2);
      const groups = card.locator(".brief-count .brief-count-group");
      expect(await groups.count()).toBeGreaterThan(0);
      for (const group of await groups.all()) {
        expect(await group.evaluate((element) => element.getClientRects().length)).toBe(1);
        await expect(group).toHaveCSS("white-space", "nowrap");
      }
    }
  });
}

for (const [team, map, reads] of [["flyquest-red", "haven", 2], ["sen-otters", "pearl", 3]] as const) {
  for (const media of ["screen", "print"] as const) {
    test(`brief marker and icon boxes stay inside the ${media} map: ${team} ${map}`, async ({ page }) => {
      await page.setViewportSize(media === "screen" ? { width: 1440, height: 900 } : { width: 1123, height: 794 });
      await page.goto(`/?view=brief&team=${team}&map=${map}`);
      await expect(page.locator(".brief-card")).toHaveCount(reads);
      if (media === "print") await page.emulateMedia({ media: "print" });
      const canvas = page.locator(media === "print" ? "#brief-map-print" : "#brief-map");
      await expect(canvas).toBeVisible();
      if (media === "print") await expect.poll(() => canvas.getAttribute("data-draw-size")).not.toBeNull();
      await expect.poll(() => canvas.getAttribute("data-marker-boxes")).not.toBeNull();
      const { boxes, width, height } = await canvas.evaluate((element: HTMLCanvasElement) => ({
        boxes: JSON.parse(element.dataset.markerBoxes!) as { left: number; top: number; right: number; bottom: number }[],
        width: element.getBoundingClientRect().width, height: element.getBoundingClientRect().height,
      }));
      expect(boxes.length).toBeGreaterThan(reads);
      for (const box of boxes) {
        expect(box.left).toBeGreaterThanOrEqual(3);
        expect(box.top).toBeGreaterThanOrEqual(3);
        expect(box.right).toBeLessThanOrEqual(width - 3);
        expect(box.bottom).toBeLessThanOrEqual(height - 3);
      }
    });
  }
  test(`print map drawing matches its column: ${team} ${map}`, async ({ page }) => {
    await page.setViewportSize({ width: 1123, height: 794 });
    await page.goto(`/?view=brief&team=${team}&map=${map}`);
    await expect(page.locator(".brief-card")).toHaveCount(reads);
    await page.emulateMedia({ media: "print" });
    const canvas = page.locator("#brief-map-print");
    await expect.poll(async () => canvas.evaluate((element: HTMLCanvasElement) => {
      const size = Number(element.dataset.drawSize);
      return size > 0 && Math.abs(size / element.getBoundingClientRect().width - 1) <= 0.15 && element.width >= 3 * size;
    })).toBe(true);
    await page.emulateMedia({ media: null });
    await page.evaluate(() => window.addEventListener("beforeprint", () => {
      const element = document.querySelector<HTMLCanvasElement>("#brief-map-print")!;
      document.documentElement.dataset.printBitmap = `${element.dataset.drawSize}:${element.width}`;
    }));
    await page.pdf({ preferCSSPageSize: true, printBackground: true });
    const [drawSize, bitmapSize] = (await page.locator("html").getAttribute("data-print-bitmap"))!.split(":").map(Number);
    expect(drawSize).toBeGreaterThan(0);
    expect(bitmapSize).toBeGreaterThanOrEqual(3 * drawSize);
  });
}

for (const media of ["screen", "print"] as const) {
  for (const deviceScaleFactor of [1, 2]) {
    test.describe(`${media} ability disc dpr ${deviceScaleFactor}`, () => {
      test.use({ deviceScaleFactor });
      test("covers the marker leader and spot dot", async ({ page }) => {
        await page.setViewportSize(media === "screen" ? { width: 1440, height: 900 } : { width: 1123, height: 794 });
        await page.goto("/?view=brief&team=flyquest-red&map=haven");
        await expect(page.locator(".brief-card")).toHaveCount(2);
        if (media === "print") await page.emulateMedia({ media: "print" });
        const canvas = page.locator(media === "print" ? "#brief-map-print" : "#brief-map");
        await expect(canvas).toBeVisible();
        if (media === "print") await expect.poll(() => canvas.getAttribute("data-draw-size")).not.toBeNull();
        await expect.poll(() => canvas.getAttribute("data-marker-boxes")).not.toBeNull();
        const pixels = await canvas.evaluate((element: HTMLCanvasElement) => {
          const boxes = JSON.parse(element.dataset.markerBoxes!) as { left: number; top: number; right: number; bottom: number }[];
          const box = boxes.at(-1)!;
          const bounds = element.getBoundingClientRect();
          const context = element.getContext("2d")!;
          const x = (box.left + box.right) / 2;
          const y = (box.top + box.bottom) / 2;
          return [[10, 0], [0, 10], [-10, 0], [0, -10]].map(([dx, dy]) => {
            const pixelX = Math.floor((x + dx * (box.right - box.left) / 26) * element.width / bounds.width);
            const pixelY = Math.floor((y + dy * (box.bottom - box.top) / 26) * element.height / bounds.height);
            return Array.from(context.getImageData(pixelX, pixelY, 1, 1).data);
          });
        });
        const fill = media === "print" ? [255, 255, 255, 255] : [11, 11, 13, 255];
        for (const pixel of pixels) {
          for (const [channel, value] of pixel.entries()) expect(Math.abs(value - fill[channel])).toBeLessThanOrEqual(8);
        }
      });
    });
  }
}

test("three-read print cards use the available height for readable type", async ({ page }) => {
  await page.setViewportSize({ width: 1123, height: 794 });
  await page.goto("/?view=brief&team=sen-otters&map=pearl");
  await expect(page.locator(".brief-card")).toHaveCount(3);
  await page.emulateMedia({ media: "print" });
  const card = page.locator(".brief-card").first();
  await expect(card).toHaveCSS("padding", "10px");
  await expect(card.locator("h3")).toHaveCSS("font-size", "14px");
  expect(parseFloat(await card.locator(".brief-rate").evaluate((element) => getComputedStyle(element).fontSize))).toBeCloseTo(32 * 4 / 3, 3);
  await expect(card.locator(".brief-plan")).toHaveCSS("font-size", "12px");
  expect(parseFloat(await card.locator(".brief-count").evaluate((element) => getComputedStyle(element).fontSize))).toBeCloseTo(8.5 * 4 / 3, 3);
});

for (const [team, map] of [["flyquest-red", "haven"], ["swimtrek-blue", "lotus"], ["g2-esports", "abyss"], ["sen-otters", "pearl"], ["swimtrek-blue", "ascent"], ["himmers", "abyss"]]) {
  test(`brief PDF fits A4 and Letter: ${team} ${map}`, async ({ page }) => {
    await page.goto(`/?view=brief&team=${team}&map=${map}`);
    await expect(page.locator(".brief-page")).toBeVisible();
    for (const options of [{ preferCSSPageSize: true }, { format: "Letter", landscape: true }]) {
      const pdf = await page.pdf({ ...options, printBackground: true });
      expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
    }
    await page.addStyleTag({ content: "@page { size: letter landscape; }" });
    const letter = await page.pdf({ printBackground: true, preferCSSPageSize: true });
    expect(letter.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? []).toHaveLength(1);
  });
}

test("all Cloud9 opponent three-read briefs fit both paper sizes", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/");
  await page.emulateMedia({ media: "print" });
  const selections = await page.evaluate(async () => {
    const index = await (await fetch("/data/index.json")).json();
    return Object.values(index.groups).flatMap((teams: any) => teams)
      .filter((team: any) => index.cloud9_opponents.includes(team.slug))
      .flatMap((team: any) => team.maps.map((map: any) => ({ team: team.slug, map: map.map })));
  });
  let threeReadCount = 0;
  for (const { team, map } of selections) {
    await page.goto(`/?view=brief&team=${encodeURIComponent(team)}&map=${encodeURIComponent(map)}`);
    await expect(page.locator(".brief-page")).toBeVisible();
    if (await page.locator(".brief-card").count() !== 3) continue;
    threeReadCount++;
    for (const card of await page.locator(".brief-card").all()) {
      const overflow = await card.evaluate((element) => Array.from(element.querySelectorAll("h3, p, .brief-rate-line, .brief-count-group")).some((child) => {
        const bounds = child.getBoundingClientRect();
        const cardBounds = element.getBoundingClientRect();
        return bounds.left < cardBounds.left - 1 || bounds.right > cardBounds.right + 1;
      }));
      expect(overflow, `${team} ${map} card overflow`).toBe(false);
    }
    const notice = (await page.locator(".brief-notice").boundingBox())!;
    const content = (await page.locator(".brief-layout").boundingBox())!;
    expect(notice.y, `${team} ${map} footer`).toBeGreaterThanOrEqual(content.y + content.height - 1);
    for (const size of ["a4", "letter"]) {
      await page.addStyleTag({ content: `@page { size: ${size} landscape; }` });
      const pdf = await page.pdf({ printBackground: true, preferCSSPageSize: true });
      expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? [], `${team} ${map} ${size}`).toHaveLength(1);
    }
  }
  expect(threeReadCount).toBeGreaterThanOrEqual(32);
});