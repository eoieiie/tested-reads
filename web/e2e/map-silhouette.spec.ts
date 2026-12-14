import { expect, test } from "@playwright/test";
import { build } from "esbuild";

let moduleCode: string;

test.beforeAll(async () => {
  const result = await build({
    stdin: { contents: 'export { drawMap } from "./src/map"; export { silhouetteMask } from "./src/silhouette";', resolveDir: process.cwd(), loader: "ts" },
    bundle: true, write: false, format: "esm", platform: "browser",
  });
  moduleCode = result.outputFiles[0].text;
});

test("Haven corridors are continuous and isolated outliers disappear on screen and print", async ({ page }) => {
  await page.route("**/__silhouette_test__.js", (route) => route.fulfill({ contentType: "text/javascript", body: moduleCode }));
  await page.goto("/");
  const result = await page.evaluate(async () => {
    const moduleUrl = "/__silhouette_test__.js";
    const { drawMap, silhouetteMask } = await import(/* @vite-ignore */ moduleUrl);
    const source = await (await fetch("/data/maps/haven.json")).json();
    const data = { ...source, sites: [], callouts: [], zones: [] };
    const occupied = new Set<string>(data.cells.filter((cell: number[]) => cell[2] >= 2).map(([x, y]: number[]) => `${x},${y}`));
    let best = { x: 0, y: 0, length: 0, holes: 0 };
    for (let y = 0; y < data.grid; y++) {
      let start = -1;
      let gap = 0;
      let holes = 0;
      for (let x = 0; x < data.grid; x++) {
        if (occupied.has(`${x},${y}`)) {
          if (start < 0) { start = x; holes = 0; }
          holes += gap;
          gap = 0;
          if (holes && x - start + 1 > best.length) best = { x: start, y, length: x - start + 1, holes };
        } else if (start >= 0 && ++gap > 1) {
          start = -1;
          gap = 0;
        }
      }
    }
    const outlier = data.cells.find(([x, y, count]: number[]) => {
      if (count < 2) return false;
      for (let dy = -6; dy <= 6; dy++) for (let dx = -6; dx <= 6; dx++) {
        if ((dx || dy) && occupied.has(`${x + dx},${y + dy}`)) return false;
      }
      return true;
    });
    const mask = silhouetteMask(data);
    const parent = document.createElement("div");
    parent.style.cssText = "width:640px;height:640px";
    document.body.append(parent);
    const samples = [];
    for (const [id, print] of [["map-test", false], ["brief-map", false], ["brief-map-print", true]] as const) {
      const canvas = document.createElement("canvas");
      canvas.id = id;
      parent.append(canvas);
      drawMap(canvas, data, undefined, [], print);
      const context = canvas.getContext("2d")!;
      const inset = id.startsWith("brief") ? 0.06 : 0;
      const extent = id.startsWith("brief") ? 0.88 : 1;
      const pixel = (x: number, y: number) => {
        const px = Math.floor((inset + x / data.grid * extent) * canvas.width);
        const py = Math.floor((inset + y / data.grid * extent) * canvas.height);
        return [...context.getImageData(px, py, 1, 1).data].slice(0, 3).join(",");
      };
      const background = pixel(0, 0);
      let gaps = 0;
      for (let x = (best.x + 0.5) * 4; x <= (best.x + best.length - 0.5) * 4; x++) {
        if (pixel(x / 4, best.y + 0.5) === background) gaps++;
      }
      let outside = 0;
      if (outlier) for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
        if (pixel(outlier[0] + 0.5 + dx / 4, outlier[1] + 0.5 + dy / 4) !== background) outside++;
      }
      samples.push({ gaps, outside });
      canvas.remove();
    }
    const canvas = document.createElement("canvas");
    parent.append(canvas);
    drawMap(canvas, source);
    const times = [];
    for (let i = 0; i < 5; i++) {
      const start = performance.now();
      drawMap(canvas, source);
      times.push(performance.now() - start);
    }
    parent.remove();
    return { length: best.length, holes: best.holes, foundOutlier: Boolean(outlier), maskFilled: mask.mask.reduce((sum: number, value: number) => sum + value, 0), samples, times };
  });
  expect(result.length).toBeGreaterThan(15);
  expect(result.holes).toBeGreaterThan(0);
  expect(result.foundOutlier).toBe(true);
  expect(result.maskFilled).toBeGreaterThan(100);
  expect(Math.max(...result.times)).toBeLessThan(50);
  for (const sample of result.samples) {
    expect(sample.gaps).toBe(0);
    expect(sample.outside).toBe(0);
  }
});

test("site shares tint the clipped shape and cached redraws remain fast", async ({ page }) => {
  await page.route("**/__silhouette_test__.js", (route) => route.fulfill({ contentType: "text/javascript", body: moduleCode }));
  await page.goto("/");
  const result = await page.evaluate(async () => {
    const moduleUrl = "/__silhouette_test__.js";
    const { drawMap } = await import(/* @vite-ignore */ moduleUrl);
    const cells = [];
    for (let y = 4; y < 28; y++) for (let x = 4; x < 28; x++) cells.push([x, y, 2]);
    const data = { map: "fake", grid: 32, cells, sites: [{ letter: "A", u: 0.25, v: 0.5 }, { letter: "B", u: 0.75, v: 0.5 }], zones: [], callouts: [] };
    const parent = document.createElement("div");
    parent.style.cssText = "width:640px;height:640px";
    const canvas = document.createElement("canvas");
    parent.append(canvas);
    document.body.append(parent);
    const pixel = (u: number, v: number) => [...canvas.getContext("2d")!.getImageData(Math.floor(u * canvas.width), Math.floor(v * canvas.height), 1, 1).data].slice(0, 3);
    drawMap(canvas, data, { siteShares: { A: 0, B: 0 } });
    const low = pixel(0.25, 0.3);
    const middle = pixel(0.5, 0.3);
    const outside = pixel(0.02, 0.02);
    drawMap(canvas, data, { siteShares: { A: 1, B: 0 } });
    const high = pixel(0.25, 0.3);
    const middleHigh = pixel(0.5, 0.3);
    const times = [];
    for (let i = 0; i < 5; i++) {
      const start = performance.now();
      drawMap(canvas, data, { siteShares: { A: 1, B: 0 } });
      times.push(performance.now() - start);
    }
    drawMap(canvas, data, { siteShares: { A: 0, B: 0 } }, [], true);
    const printLow = pixel(0.25, 0.3);
    const printMiddle = pixel(0.5, 0.3);
    drawMap(canvas, data, { siteShares: { A: 1, B: 0 } }, [], true);
    const printHigh = pixel(0.25, 0.3);
    const printMiddleHigh = pixel(0.5, 0.3);
    parent.remove();
    return { low, high, middle, middleHigh, outside, times, printLow, printHigh, printMiddle, printMiddleHigh };
  });
  expect(result.high[0]).toBeGreaterThan(result.low[0] + 20);
  expect(result.middleHigh).toEqual(result.middle);
  expect(result.outside).toEqual([16, 16, 18]);
  expect(Math.max(...result.times)).toBeLessThan(50);
  expect(result.printHigh[0]).toBeLessThan(result.printLow[0] - 20);
  expect(result.printMiddleHigh).toEqual(result.printMiddle);
});