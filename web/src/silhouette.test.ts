import { describe, expect, it, vi } from "vitest";
import { removeSmallComponents, silhouetteGeometry, silhouetteMask, simplifyOutline, siteForPoint, traceOutline } from "./silhouette";
import type { MapData } from "./data";
import haven from "../public/data/maps/haven.json";

describe("map silhouette geometry", () => {
  it("keeps two substantial blobs and removes an isolated cell", () => {
    const width = 32;
    const mask = new Uint8Array(width * width);
    for (let y = 2; y < 14; y++) for (let x = 2; x < 14; x++) mask[y * width + x] = 1;
    for (let y = 18; y < 30; y++) for (let x = 18; x < 30; x++) mask[y * width + x] = 1;
    mask[2 * width + 29] = 1;
    const cleaned = removeSmallComponents(mask, width, width);
    expect(cleaned[2 * width + 29]).toBe(0);
    expect(cleaned.reduce((sum, value) => sum + value, 0)).toBe(288);
    expect(mask[2 * width + 29]).toBe(1);
    expect(removeSmallComponents(new Uint8Array(4), 2, 2)).toEqual(new Uint8Array(4));
  });

  it("drops components under three percent of the main shape except protected locations", () => {
    const width = 60;
    const mask = new Uint8Array(width * width);
    for (let y = 1; y <= 20; y++) for (let x = 1; x <= 20; x++) mask[y * width + x] = 1;
    for (let y = 2; y < 5; y++) for (let x = 30; x < 33; x++) mask[y * width + x] = 1;
    for (let y = 10; y < 13; y++) for (let x = 30; x < 33; x++) mask[y * width + x] = 1;
    for (let y = 20; y < 24; y++) for (let x = 30; x < 33; x++) mask[y * width + x] = 1;
    const cleaned = removeSmallComponents(mask, width, width, [{ x: 31, y: 11 }]);
    expect(cleaned[3 * width + 31]).toBe(0);
    expect(cleaned[11 * width + 31]).toBe(1);
    expect(cleaned[21 * width + 31]).toBe(1);
    expect(cleaned.reduce((sum, value) => sum + value, 0)).toBe(421);
  });

  it("draws only anchored detached components of the real Haven map", () => {
    const width = haven.grid * 2 + 16;
    const pixels = new Uint8ClampedArray(width * width * 4);
    const context = {
      clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), fill: vi.fn(),
      drawImage: () => {
        const source = pixels.slice();
        let weightSum = 0;
        for (let dy = -6; dy <= 6; dy++) for (let dx = -6; dx <= 6; dx++) weightSum += Math.exp(-(dx * dx + dy * dy) / 8);
        for (let y = 0; y < width; y++) for (let x = 0; x < width; x++) {
          let alpha = 0;
          for (let dy = -6; dy <= 6; dy++) for (let dx = -6; dx <= 6; dx++) {
            if (x + dx >= 0 && x + dx < width && y + dy >= 0 && y + dy < width) {
              alpha += source[((y + dy) * width + x + dx) * 4 + 3] * Math.exp(-(dx * dx + dy * dy) / 8);
            }
          }
          pixels[(y * width + x) * 4 + 3] = alpha / weightSum;
        }
      },
      arc: (centerX: number, centerY: number, radius: number) => {
        for (let y = Math.max(0, Math.floor(centerY - radius)); y <= Math.min(width - 1, Math.ceil(centerY + radius)); y++) {
          for (let x = Math.max(0, Math.floor(centerX - radius)); x <= Math.min(width - 1, Math.ceil(centerX + radius)); x++) {
            if (Math.hypot(x - centerX, y - centerY) <= radius) pixels[(y * width + x) * 4 + 3] = 255;
          }
        }
      },
      getImageData: () => ({ data: pixels }),
    };
    vi.stubGlobal("document", { createElement: () => ({ width, height: width, getContext: () => context }) });
    const anchors = [...haven.sites, ...haven.callouts].map(({ u, v }) => ({ x: Math.floor(8 + u * haven.grid * 2), y: Math.floor(8 + v * haven.grid * 2) }));
    const { mask: cleaned } = silhouetteMask(haven as unknown as MapData);
    const outlines = traceOutline(cleaned, width, width);
    const mainArea = cleaned.reduce((sum, value) => sum + value, 0);
    const remaining = cleaned.slice();
    const components: number[][] = [];
    for (let start = 0; start < remaining.length; start++) {
      if (!remaining[start]) continue;
      const component = [start];
      remaining[start] = 0;
      for (let i = 0; i < component.length; i++) {
        const x = component[i] % width;
        const y = Math.floor(component[i] / width);
        for (const [dx, dy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) {
          const nx = x + dx, ny = y + dy, next = ny * width + nx;
          if (nx >= 0 && nx < width && ny >= 0 && ny < width && remaining[next]) {
            remaining[next] = 0;
            component.push(next);
          }
        }
      }
      components.push(component);
    }
    components.sort((a, b) => b.length - a.length);
    const anchorIndices = anchors.map(({ x, y }) => y * width + x);
    expect(mainArea).toBeGreaterThan(0);
    expect(outlines.length).toBeGreaterThan(0);
    expect(cleaned.reduce((sum, value) => sum + value, 0)).toBeLessThan(pixels.reduce((sum, value, index) => sum + (index % 4 === 3 && value >= 64 ? 1 : 0), 0));
    expect(components.slice(1).every((component) => component.some((index) => anchorIndices.includes(index)))).toBe(true);
    vi.unstubAllGlobals();
  });

  it("traces closed boundaries and simplifies a one-cell staircase", () => {
    const width = 24;
    const mask = new Uint8Array(width * width);
    for (let y = 2; y < 18; y++) for (let x = 2; x <= y; x++) mask[y * width + x] = 1;
    const outlines = traceOutline(mask, width, width);
    expect(outlines).toHaveLength(1);
    const simplified = simplifyOutline(outlines[0], 0.6);
    expect(simplified.length).toBeLessThan(outlines[0].length / 3);
    expect(simplified.some((point, index) => {
      const next = simplified[(index + 1) % simplified.length];
      return Math.abs(point.x - next.x) === 1 && Math.abs(point.y - next.y) === 1;
    })).toBe(false);
    expect(simplifyOutline([], 0.6)).toEqual([]);
  });

  it("uses the same square-root distance ratio and untinted mid band as zones", () => {
    const sites = [{ letter: "A", u: 0, v: 0 }, { letter: "B", u: 1, v: 0 }];
    expect(siteForPoint(0.1, 0, sites)).toBe(0);
    expect(siteForPoint(0.9, 0, sites)).toBe(1);
    expect(siteForPoint(0.4, 0, sites)).toBe(-1);
    expect(siteForPoint(0.5, 0, sites.slice(0, 1))).toBe(0);
    expect(siteForPoint(0, 0, [])).toBe(-1);
  });

  it("rasterises eligible cells once and caches masks and size-specific curved paths", () => {
    const arc = vi.fn();
    const getImageData = vi.fn((_x: number, _y: number, width: number, height: number) => {
      const pixels = new Uint8ClampedArray(width * height * 4);
      for (let y = 9; y < 15; y++) for (let x = 9; x < 15; x++) pixels[(y * width + x) * 4 + 3] = 255;
      return { data: pixels };
    });
    const context = { beginPath: vi.fn(), moveTo: vi.fn(), arc, fill: vi.fn(), drawImage: vi.fn(), getImageData, filter: "" };
    vi.stubGlobal("document", { createElement: vi.fn(() => ({ getContext: () => context })) });
    class TestPath {
      moveTo = vi.fn();
      quadraticCurveTo = vi.fn();
      closePath = vi.fn();
      rect = vi.fn();
    }
    vi.stubGlobal("Path2D", TestPath);
    const data: MapData = { map: "fake", grid: 10, cells: [[1, 1, 2], [8, 8, 1]], sites: [{ u: 0.2, v: 0.2, letter: "A" }], zones: [], callouts: [] };
    const mask = silhouetteMask(data);
    expect(arc).toHaveBeenCalledTimes(1);
    expect(mask.mask.reduce((sum, value) => sum + value, 0)).toBe(36);
    expect(silhouetteMask(data)).toBe(mask);
    const geometry = silhouetteGeometry(data, 200, 200, 0, 0);
    expect(silhouetteGeometry(data, 200, 200, 0, 0)).toBe(geometry);
    expect(silhouetteGeometry(data, 100, 100, 0, 0)).not.toBe(geometry);
    expect(getImageData).toHaveBeenCalledTimes(1);
    expect((geometry.outline as unknown as TestPath).quadraticCurveTo).toHaveBeenCalled();
    expect((geometry.regions[0] as unknown as TestPath).quadraticCurveTo).toHaveBeenCalled();
    expect((geometry.regions[0] as unknown as TestPath).rect).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});