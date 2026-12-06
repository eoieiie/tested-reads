import { describe, expect, it, vi } from "vitest";
import type { MapData } from "./data";
import { densityLegendLabels, densityThresholds, drawMap } from "./map";

describe("map canvas", () => {
  it("calculates five per-layer quantile thresholds", () => {
    expect(densityThresholds([[0, 0, 1], [1, 0, 2], [2, 0, 3], [3, 0, 4], [4, 0, 5], [5, 0, 6], [6, 0, 7], [7, 0, 8], [8, 0, 9], [9, 0, 10]])).toEqual([2, 4, 6, 8, 10]);
    expect(densityThresholds([[0, 0, 1], [1, 0, 1], [2, 0, 2]])).toEqual([1, 2]);
    expect(densityThresholds([])).toEqual([]);
    expect(densityLegendLabels([1, 3, 6, 10])).toEqual(["1", "2–3", "4–6", "7+"]);
    expect(densityLegendLabels([1, 2, 3, 4, 5])).toEqual(["1", "2", "3", "4", "5+"]);
  });

  it("draws aggregate density, site labels, and the selected site", () => {
    vi.stubGlobal("window", { devicePixelRatio: 1 });
    const context = {
      arc: vi.fn(),
      beginPath: vi.fn(),
      clearRect: vi.fn(),
      fill: vi.fn(),
      fillRect: vi.fn(),
      fillText: vi.fn(),
      drawImage: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      setTransform: vi.fn(),
      stroke: vi.fn(),
      filter: "none",
    } as unknown as CanvasRenderingContext2D;
    const offscreen = {
      width: 0,
      height: 0,
      getContext: () => context,
    } as unknown as HTMLCanvasElement;
    vi.stubGlobal("document", { createElement: () => offscreen });
    const canvas = {
      width: 0,
      height: 0,
      getBoundingClientRect: () => ({ width: 320, height: 200 }),
      getContext: () => context,
    } as unknown as HTMLCanvasElement;
    const data: MapData = {
      map: "testmap",
      grid: 10,
      cells: [[2, 3, 5]],
      sites: [{ letter: "A", u: 0.2, v: 0.3 }, { letter: "B", u: 0.8, v: 0.7 }],
      zones: [{ name: "Site A", u: 0.2, v: 0.3 }],
      callouts: [{ name: "A Main", u: 0.25, v: 0.35 }],
    };

    drawMap(canvas, data, {
      feature: "a40",
      text: "Thin site at 0:40: Site A",
      site: "A",
      layer: {
        grid: 64,
        cells: [[1, 2, 2]],
        spot: { u: 0.25, v: 0.35, name: "A Main" },
        site: "A",
      },
    });

    expect(context.fillRect).toHaveBeenCalledTimes(3);
    expect(context.filter).toBe("blur(3.75px)");
    expect(context.drawImage).toHaveBeenCalledWith(offscreen, 0, 0, 320, 200);
    expect(context.fillText).toHaveBeenCalledWith("A", 64, 60);
    expect(context.stroke).toHaveBeenCalledTimes(2);
  });
});