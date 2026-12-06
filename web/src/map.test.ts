import { describe, expect, it, vi } from "vitest";
import type { MapData } from "./data";
import { drawMap } from "./map";

describe("map canvas", () => {
  it("draws aggregate density, site labels, and the selected site", () => {
    vi.stubGlobal("window", { devicePixelRatio: 1 });
    const context = {
      arc: vi.fn(),
      beginPath: vi.fn(),
      clearRect: vi.fn(),
      fill: vi.fn(),
      fillRect: vi.fn(),
      fillText: vi.fn(),
      setTransform: vi.fn(),
      stroke: vi.fn(),
    } as unknown as CanvasRenderingContext2D;
    const canvas = {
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
    expect(context.fillText).toHaveBeenCalledWith("A", 64, 60);
    expect(context.stroke).toHaveBeenCalledTimes(2);
  });
});