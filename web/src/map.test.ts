import { describe, expect, it, vi } from "vitest";
import type { MapData } from "./data";
import { briefArrowGeometry, briefClampBox, briefMapPoint, briefMarkerPlacement, densityColors, densityLegendLabels, densityThresholds, drawMap, mapRenderMode, observeMap, placeMarkers, routeCallout, routeGeometry } from "./map";
import haven from "../public/data/maps/haven.json";

vi.mock("./silhouette", () => ({
  silhouetteGeometry: (data: MapData) => ({ outline: { kind: "outline" }, regions: data.sites.map(() => ({ kind: "region" })) }),
}));

describe("map canvas", () => {
  it.each([{ u: 0, v: 0.5 }, { u: 1, v: 0.5 }, { u: 0.5, v: 0 }, { u: 0.5, v: 1 }, { u: 0, v: 0 }, { u: 1, v: 1 }])("keeps brief marker and icon inside at $u, $v", (point) => {
    const width = 216;
    const height = 216;
    const mapped = briefMapPoint(point, width, height);
    expect(mapped.x).toBeCloseTo(width * (0.06 + point.u * 0.88));
    expect(mapped.y).toBeCloseTo(height * (0.06 + point.v * 0.88));
    const placement = briefMarkerPlacement(mapped, width, height);
    for (const box of [placement.markerBox, placement.iconBox]) {
      expect(box.left).toBeGreaterThanOrEqual(3);
      expect(box.top).toBeGreaterThanOrEqual(3);
      expect(box.right).toBeLessThanOrEqual(width - 3);
      expect(box.bottom).toBeLessThanOrEqual(height - 3);
    }
    expect(placement.icon.x < placement.marker.x).toBe(point.u > 0.5);
    expect(Math.abs(placement.icon.x - placement.marker.x)).toBeGreaterThanOrEqual(25);
  });

  it("keeps brief arrow vertices and fallback labels within the margin", () => {
    for (const angle of [0, Math.PI / 2, Math.PI, -Math.PI / 2]) {
      for (const tip of [{ x: 0, y: 0 }, { x: 216, y: 216 }]) {
        for (const point of briefArrowGeometry(tip, angle, 216, 216)) {
          expect(point.x).toBeGreaterThanOrEqual(3);
          expect(point.y).toBeGreaterThanOrEqual(3);
          expect(point.x).toBeLessThanOrEqual(213);
          expect(point.y).toBeLessThanOrEqual(213);
        }
      }
    }
    expect(briefClampBox({ left: -20, right: 80, top: 210, bottom: 226 }, 216, 216))
      .toEqual({ left: 3, right: 103, top: 197, bottom: 213 });
  });

  it("respects a larger logical margin when the print bitmap is scaled down", () => {
    const placement = briefMarkerPlacement({ x: 0, y: 0 }, 216, 216, 5);
    expect(placement.markerBox.left).toBe(5);
    expect(placement.iconBox.top).toBe(5);
    expect(placeMarkers([{ u: 0, v: 0 }], [], 216, 216, [], 17)).toEqual([{ x: 17, y: 17 }]);
    expect(briefClampBox({ left: -10, right: 30, top: 0, bottom: 16 }, 216, 216, 5).left).toBe(5);
    expect(briefArrowGeometry({ x: 0, y: 0 }, 0, 216, 216, 5)[0]).toEqual({ x: 5, y: 5 });
  });

  it("keeps a brief icon on its inward side without covering the approaching route", () => {
    for (const [x, direction] of [[50, { x: -1, y: -0.02 }], [166, { x: 1, y: 0.02 }]] as const) {
      const { marker, icon, iconBox } = briefMarkerPlacement({ x, y: 108 }, 216, 216, 3, direction);
      expect(icon.x < marker.x).toBe(x > 108);
      expect((icon.x - marker.x) * direction.x + (icon.y - marker.y) * direction.y).toBeGreaterThan(0);
      expect(Math.abs(icon.y - marker.y)).toBeGreaterThanOrEqual(25);
      expect(iconBox.top).toBeGreaterThanOrEqual(3);
      expect(iconBox.bottom).toBeLessThanOrEqual(213);
    }
  });
  it("moves the cast label to the next candidate when its preferred position is occupied", () => {
    const spot = { x: 200, y: 150 };
    const origin = { x: 300, y: 150 };
    const preferred = routeGeometry(500, 300, spot, origin, 60, 110);
    const obstacle = { ...preferred.castLabel, left: preferred.castLabel.right - 2 };
    const next = routeGeometry(500, 300, spot, origin, 60, 110, { boxes: [obstacle] });
    expect(next.castLabel).toEqual({ left: 145, right: 255, top: 164, bottom: 180 });
    const line = { start: { x: obstacle.left, y: obstacle.top }, end: { x: obstacle.right, y: obstacle.bottom }, padding: 1 };
    expect(routeGeometry(500, 300, spot, origin, 60, 110, { segments: [line] }).castLabel).toEqual(next.castLabel);
    const routeBlocked = routeGeometry(500, 300, spot, origin, 60, 110, { boxes: [preferred.routeLabel] });
    expect(routeBlocked.routeLabel).not.toEqual(preferred.routeLabel);
    expect(routeBlocked.routeLabel.right <= preferred.routeLabel.left || routeBlocked.routeLabel.left >= preferred.routeLabel.right
      || routeBlocked.routeLabel.bottom <= preferred.routeLabel.top || routeBlocked.routeLabel.top >= preferred.routeLabel.bottom).toBe(true);
    const fallback = routeGeometry(500, 300, spot, origin, 60, 110, { boxes: [
      { left: 0, right: 500, top: 0, bottom: 300 }, obstacle,
    ] });
    expect(fallback.castLabel).toEqual(next.castLabel);
    const withoutRoute = routeGeometry(500, 300, spot, spot, 0, 110, { boxes: [obstacle], withoutRoute: true });
    expect(withoutRoute.castLabel).toEqual({ left: 145, right: 255, top: 164, bottom: 180 });
  });

  it.each([[404, 508.140625, false], [701.8125, 350.90625, true]] as const)("avoids Haven sites and brief markers at %i by %i", (width, height, brief) => {
    const spot = haven.callouts.find((callout) => callout.name === "C Garage")!;
    const origin = haven.callouts.find((callout) => callout.name === "Mid Doors")!;
    const siteBoxes = haven.sites.map((site) => ({
      left: site.u * width - 16, right: site.u * width + 16,
      top: site.v * height - 16, bottom: site.v * height + 16,
    }));
    const siteLabels = haven.zones.map((zone) => ({
      left: zone.u * width - 24, right: zone.u * width + 24,
      top: Math.min(height - 15, zone.v * height + 14) - 3,
      bottom: Math.min(height - 15, zone.v * height + 14) + 16,
    }));
    const markers = brief ? [spot, haven.callouts.find((callout) => callout.name === "B Site")!] : [];
    const badges = haven.sites.map((site) => ({ x: site.u * width, y: site.v * height, radius: 13 }));
    const positions = placeMarkers(markers, siteLabels, width, height, badges);
    expect(positions).toHaveLength(markers.length);
    const markerBoxes = positions.map((position) => ({ left: position!.x - 12, right: position!.x + 12, top: position!.y - 12, bottom: position!.y + 12 }));
    const segments = positions.map((position, index) => ({ start: position!, end: { x: markers[index].u * width, y: markers[index].v * height }, padding: 1 }));
    const geometry = routeGeometry(width, height, { x: spot.u * width, y: spot.v * height },
      { x: origin.u * width, y: origin.v * height }, 60, 130, { boxes: [...siteBoxes, ...siteLabels, ...markerBoxes], segments });
    for (const other of [...siteBoxes, ...siteLabels, ...markerBoxes, geometry.discBox, geometry.routeLabel]) {
      expect(geometry.castLabel.right <= other.left || geometry.castLabel.left >= other.right
        || geometry.castLabel.bottom <= other.top || geometry.castLabel.top >= other.bottom).toBe(true);
    }
    expect(geometry.castLabel.left).toBeGreaterThanOrEqual(4);
    expect(geometry.castLabel.right).toBeLessThanOrEqual(width - 4);
    expect(geometry.castLabel.top).toBeGreaterThanOrEqual(4);
    expect(geometry.castLabel.bottom).toBeLessThanOrEqual(height - 4);
    for (let step = 0; step <= 100; step += 1) {
      const x = geometry.tail.x + (geometry.tip.x - geometry.tail.x) * step / 100;
      const y = geometry.tail.y + (geometry.tip.y - geometry.tail.y) * step / 100;
      expect(x < geometry.castLabel.left - 7 || x > geometry.castLabel.right + 7
        || y < geometry.castLabel.top - 7 || y > geometry.castLabel.bottom + 7).toBe(true);
      for (const segment of segments) {
        const markerX = segment.start.x + (segment.end.x - segment.start.x) * step / 100;
        const markerY = segment.start.y + (segment.end.y - segment.start.y) * step / 100;
        expect(markerX < geometry.castLabel.left - 1 || markerX > geometry.castLabel.right + 1
          || markerY < geometry.castLabel.top - 1 || markerY > geometry.castLabel.bottom + 1).toBe(true);
      }
    }
  });
  it("keeps route labels, disc and arrow separated in both directions and near edges", () => {
    const cases = [
      { spot: { x: 300, y: 180 }, origin: { x: 250, y: 145 } },
      { spot: { x: 300, y: 180 }, origin: { x: 380, y: 180 } },
      { spot: { x: 10, y: 90 }, origin: { x: 8, y: 90 } },
      { spot: { x: 500, y: 10 }, origin: { x: 500, y: 10 } },
    ];
    for (const { spot, origin } of cases) {
      const { direction, tip, tail, disc, discBox, routeLabel, castLabel } = routeGeometry(570, 340, spot, origin, 70, 145);
      expect((disc.x - spot.x) * direction.x + (disc.y - spot.y) * direction.y).toBeCloseTo(23);
      expect(Math.hypot(tip.x - tail.x, tip.y - tail.y)).toBeGreaterThanOrEqual(44);
      expect(Math.hypot(spot.x - tip.x, spot.y - tip.y)).toBeCloseTo(10);
      if (spot.x === 300) {
        const furthestAlong = Math.max((routeLabel.left - tail.x) * direction.x, (routeLabel.right - tail.x) * direction.x)
          + Math.max((routeLabel.top - tail.y) * direction.y, (routeLabel.bottom - tail.y) * direction.y);
        expect(furthestAlong).toBeLessThan(0);
      }
      const boxes = [routeLabel, castLabel, discBox];
      for (let i = 0; i < boxes.length; i += 1) {
        const a = boxes[i];
        for (const b of boxes.slice(i + 1)) {
          expect(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom).toBe(true);
        }
        for (let step = 0; step <= 100; step += 1) {
          const x = tail.x + (tip.x - tail.x) * step / 100;
          const y = tail.y + (tip.y - tail.y) * step / 100;
          expect(x < a.left - 1.25 || x > a.right + 1.25 || y < a.top - 1.25 || y > a.bottom + 1.25).toBe(true);
        }
      }
      for (const box of [routeLabel, castLabel]) {
        expect(box.left).toBeGreaterThanOrEqual(0);
        expect(box.right).toBeLessThanOrEqual(570);
        expect(box.top).toBeGreaterThanOrEqual(0);
        expect(box.bottom).toBeLessThanOrEqual(340);
      }
    }
  });
  it("places markers clear of callout labels and each other within the canvas", () => {
    const markers = [{ u: 0.5, v: 0.5 }, { u: 0.5, v: 0.5 }, { u: 0, v: 0 }];
    const boxes = [{ left: 80, right: 120, top: 90, bottom: 110 }];
    const positions = placeMarkers(markers, boxes, 200, 200);
    expect(positions).toHaveLength(3);
    for (const position of positions) {
      expect(position).not.toBeNull();
      const { x, y } = position!;
      expect(x).toBeGreaterThanOrEqual(11);
      expect(x).toBeLessThanOrEqual(189);
      expect(y).toBeGreaterThanOrEqual(11);
      expect(y).toBeLessThanOrEqual(189);
      const nearestX = Math.max(boxes[0].left, Math.min(x, boxes[0].right));
      const nearestY = Math.max(boxes[0].top, Math.min(y, boxes[0].bottom));
      expect(Math.hypot(x - nearestX, y - nearestY)).toBeGreaterThanOrEqual(11);
    }
    expect(positions[0]).not.toEqual({ x: 100, y: 100 });
    expect(Math.hypot(positions[0]!.x - positions[1]!.x, positions[0]!.y - positions[1]!.y)).toBeGreaterThanOrEqual(24);
    expect(placeMarkers([{ u: 0.5, v: 0.5 }], [], 20, 20)).toEqual([null]);
    expect(placeMarkers([{ u: 0.5, v: 0.5 }], [{ left: 40, right: 160, top: 40, bottom: 160 }], 200, 200)).toEqual([{ x: 11, y: 11 }]);
    expect(placeMarkers([{ u: 0.5, v: 0.5 }], [{ left: 0, right: 200, top: 0, bottom: 200 }], 200, 200)).toEqual([null]);
    expect(placeMarkers([{ u: 0.5, v: 0.5 }], [], 200, 200, [{ x: 100, y: 100, radius: 13 }])).toEqual([{ x: 126, y: 100 }]);
    expect(placeMarkers([{ u: 0.59, v: 0.59 }], [], 200, 200, [{ x: 100, y: 100, radius: 13 }])).toEqual([{ x: 118, y: 118 }]);
  });
  it("uses dots for fewer than ten occupied cells and heatmap at ten", () => {
    expect(mapRenderMode(0)).toBe("dots");
    expect(mapRenderMode(9)).toBe("dots");
    expect(mapRenderMode(10)).toBe("heatmap");
  });

  it("calculates five per-layer quantile thresholds", () => {
    expect(densityColors).toEqual(["rgba(212,255,63,.35)", "rgba(212,255,63,.475)", "rgba(212,255,63,.6)", "rgba(212,255,63,.725)", "rgba(212,255,63,.85)"]);
    expect(densityThresholds([[0, 0, 1], [1, 0, 2], [2, 0, 3], [3, 0, 4], [4, 0, 5], [5, 0, 6], [6, 0, 7], [7, 0, 8], [8, 0, 9], [9, 0, 10]])).toEqual([2, 4, 6, 8, 10]);
    expect(densityThresholds([[0, 0, 1], [1, 0, 1], [2, 0, 2]])).toEqual([1, 2]);
    expect(densityThresholds([])).toEqual([]);
    expect(densityLegendLabels([1, 3, 6, 10])).toEqual(["1", "2–3", "4–6", "7+"]);
    expect(densityLegendLabels([1, 2, 3, 4, 5])).toEqual(["1", "2", "3", "4", "5+"]);
  });

  it("sizes from the independent area and ignores subpixel observer changes", () => {
    const bounds = { width: 320.25, height: 200.25 };
    const area = { getBoundingClientRect: () => bounds };
    const getContext = vi.fn(() => null);
    const canvas = { width: 0, height: 0, style: { width: "", height: "" }, parentElement: area, getContext } as unknown as HTMLCanvasElement;
    const printCanvas = { width: 0, height: 0, style: { width: "", height: "" }, parentElement: area, getContext: vi.fn(() => null) } as unknown as HTMLCanvasElement;
    const observed = vi.fn();
    let callback: ResizeObserverCallback;
    const windowStub = { devicePixelRatio: 2 };
    vi.stubGlobal("window", windowStub);
    vi.stubGlobal("ResizeObserver", class {
      constructor(notify: ResizeObserverCallback) { callback = notify; }
      observe = observed;
    });
    const data: MapData = { map: "fake", grid: 1, cells: [], sites: [], zones: [], callouts: [] };
    const observer = observeMap(canvas, data, undefined, [], printCanvas);
    expect(observed).toHaveBeenCalledWith(area);
    expect([canvas.style.width, canvas.style.height, canvas.width, canvas.height]).toEqual(["320.25px", "200.25px", 641, 401]);
    expect([printCanvas.style.width, printCanvas.style.height, printCanvas.width, printCanvas.height]).toEqual(["320.25px", "200.25px", 641, 401]);
    callback!([], observer);
    bounds.width = 0;
    bounds.height = 0;
    callback!([], observer);
    bounds.width = 320.25;
    bounds.height = 200.25;
    bounds.width += 0.75;
    bounds.height += 0.75;
    callback!([], observer);
    expect(getContext).toHaveBeenCalledTimes(1);
    bounds.width += 0.25;
    callback!([], observer);
    expect(getContext).toHaveBeenCalledTimes(2);
    expect([canvas.style.width, canvas.style.height, canvas.width, canvas.height]).toEqual(["321.25px", "201px", 643, 402]);
    windowStub.devicePixelRatio = 1;
    callback!([], observer);
    expect([canvas.width, canvas.height]).toEqual([321, 201]);
    expect([printCanvas.width, printCanvas.height]).toEqual([321, 201]);
    vi.unstubAllGlobals();
  });

  it("draws the print canvas at the requested square size with at least triple resolution", () => {
    const area = { getBoundingClientRect: () => ({ width: 680, height: 680 }) };
    const canvas = { width: 0, height: 0, style: {}, dataset: {}, parentElement: area, getContext: vi.fn(() => null) } as unknown as HTMLCanvasElement;
    const printCanvas = { width: 0, height: 0, style: {}, dataset: {}, parentElement: area, getContext: vi.fn(() => null) } as unknown as HTMLCanvasElement;
    let callback: ResizeObserverCallback;
    const media = { matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() };
    const windowStub = { devicePixelRatio: 1, matchMedia: vi.fn(() => media), addEventListener: vi.fn(), removeEventListener: vi.fn() };
    vi.stubGlobal("window", windowStub);
    vi.stubGlobal("ResizeObserver", class {
      constructor(notify: ResizeObserverCallback) { callback = notify; }
      observe = vi.fn();
      disconnect = vi.fn();
    });
    const data: MapData = { map: "fake", grid: 1, cells: [], sites: [], zones: [], callouts: [] };
    const observer = observeMap(canvas, data, undefined, [], printCanvas, 258.9);
    expect([canvas.width, canvas.height]).toEqual([680, 680]);
    expect([printCanvas.width, printCanvas.height]).toEqual([680, 680]);
    media.matches = true;
    media.addEventListener.mock.calls[0][1]();
    expect([printCanvas.width, printCanvas.height, printCanvas.dataset.drawSize]).toEqual([777, 777, "258.9"]);
    windowStub.devicePixelRatio = 4;
    callback!([], observer);
    expect([printCanvas.width, printCanvas.height]).toEqual([1036, 1036]);
    expect(printCanvas.getContext).toHaveBeenCalledTimes(3);
    media.matches = false;
    windowStub.addEventListener.mock.calls[0][1]();
    expect([printCanvas.width, printCanvas.height]).toEqual([1036, 1036]);
    windowStub.addEventListener.mock.calls[1][1]();
    expect([printCanvas.width, printCanvas.height]).toEqual([2720, 2720]);
    observer.disconnect();
    expect(media.removeEventListener).toHaveBeenCalledOnce();
    expect(windowStub.removeEventListener).toHaveBeenCalledTimes(2);
    vi.unstubAllGlobals();
  });

  it("draws aggregate density, site labels, and the selected site", () => {
    vi.stubGlobal("window", { devicePixelRatio: 1 });
    const context = {
      arc: vi.fn(),
      beginPath: vi.fn(),
      clearRect: vi.fn(),
      clip: vi.fn(),
      closePath: vi.fn(),
      fill: vi.fn(),
      fillRect: vi.fn(),
      fillText: vi.fn(),
      measureText: vi.fn(() => ({ width: 30 })),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      drawImage: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      scale: vi.fn(),
      setTransform: vi.fn(),
      stroke: vi.fn(),
      translate: vi.fn(),
      filter: "none",
    } as unknown as CanvasRenderingContext2D;
    const strokeStyles: (string | CanvasGradient | CanvasPattern)[] = [];
    vi.mocked(context.stroke).mockImplementation(() => { strokeStyles.push(context.strokeStyle); });
    const offscreen = {
      width: 0,
      height: 0,
      getContext: () => context,
    } as unknown as HTMLCanvasElement;
    vi.stubGlobal("document", { createElement: () => offscreen });
    const canvas = {
      width: 0,
      height: 0,
      style: { width: "", height: "" },
      parentElement: { getBoundingClientRect: () => ({ width: 320, height: 200 }) },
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
        cells: [
          [1, 2, 2], [2, 3, 3], [3, 4, 4], [4, 5, 5], [5, 6, 6],
          [6, 7, 7], [7, 8, 8], [8, 9, 9], [9, 10, 10], [10, 11, 11],
        ],
        spot: { u: 0.25, v: 0.35, name: "A Main" },
        site: "A",
      },
    });

    expect(context.fillRect).toHaveBeenCalledTimes(11);
    expect(context.filter).toBe("blur(3.75px)");
    expect(context.drawImage).toHaveBeenCalledWith(offscreen, 0, 0, 320, 200);
    expect(context.fillText).toHaveBeenCalledWith("A", 64, 60);
    expect(context.stroke).toHaveBeenCalledTimes(3);
    expect(context.clip).toHaveBeenCalledWith({ kind: "outline" }, "evenodd");
    expect(strokeStyles[0]).toBe("rgba(244,244,246,.35)");
    drawMap(canvas, data, {
      feature: "c",
      layer: { grid: 64, cells: [], spot: { u: 0.25, v: 0.35, name: "A Main" }, site: null },
    });
    expect(context.fillText).toHaveBeenCalledWith("Cast from: A Main", expect.any(Number), expect.any(Number), 30);
    const route = { feature: "c", approach: "A Main", layer: { grid: 64, cells: [] as [number, number, number][], spot: { u: 0.6, v: 0.6, name: "A Site" }, site: null } };
    expect(routeCallout(data, route)).toEqual(data.callouts[0]);
    expect(routeCallout(data, { ...route, approach: "Missing" })).toBeUndefined();
    expect(routeCallout(data, { ...route, layer: { ...route.layer, spot: null } })).toBeUndefined();
    expect(routeCallout(data, { ...route, feature: "f" })).toBeUndefined();
    vi.mocked(context.moveTo).mockClear();
    vi.mocked(context.lineTo).mockClear();
    const strokes: { color: string | CanvasGradient | CanvasPattern; width: number }[] = [];
    vi.mocked(context.stroke).mockImplementation(() => { strokes.push({ color: context.strokeStyle, width: context.lineWidth }); });
    drawMap(canvas, data, route);
    expect(context.moveTo).toHaveBeenCalledWith(80, 70);
    expect(context.lineTo).toHaveBeenCalledTimes(3);
    expect(context.closePath).toHaveBeenCalled();
    expect(strokes).toContainEqual({ color: "#FFFFFF", width: 2.5 });
    strokes.length = 0;
    vi.mocked(context.moveTo).mockClear();
    drawMap(canvas, data, route, [], true);
    expect(context.moveTo).toHaveBeenCalledWith(80, 70);
    expect(strokes).toContainEqual({ color: "rgb(17,17,20)", width: 2.5 });
    expect(strokes).toContainEqual({ color: "#4D7C0F", width: 3 });
    expect(context.fillText).toHaveBeenCalledWith("A Main", expect.any(Number), expect.any(Number));
    vi.mocked(context.moveTo).mockClear();
    vi.mocked(context.lineTo).mockClear();
    drawMap(canvas, data, { ...route, layer: { ...route.layer, spot: { u: 0.25, v: 0.35, name: "A Main" } } });
    const tail = vi.mocked(context.moveTo).mock.calls[0];
    const tip = vi.mocked(context.lineTo).mock.calls[0];
    expect(Math.hypot(tip[0] - tail[0], tip[1] - tail[1])).toBeGreaterThanOrEqual(44);
    vi.mocked(context.moveTo).mockClear();
    vi.mocked(context.lineTo).mockClear();
    drawMap(canvas, { ...data, callouts: [{ name: "A Main", u: 0.02, v: 0.35 }] }, { ...route, layer: { ...route.layer, spot: { u: 0.03, v: 0.35, name: "A Site" } } });
    const edgeTail = vi.mocked(context.moveTo).mock.calls[0];
    const edgeTip = vi.mocked(context.lineTo).mock.calls[0];
    expect(edgeTail[0]).toBeGreaterThanOrEqual(0);
    expect(Math.hypot(edgeTip[0] - edgeTail[0], edgeTip[1] - edgeTail[1])).toBeGreaterThanOrEqual(44);
    vi.stubGlobal("Path2D", class {});
    drawMap(canvas, data, { ...route, ability: "turret" });
    const layout = routeGeometry(320, 200, { x: 192, y: 120 }, { x: 80, y: 70 }, 30, 30);
    expect(context.arc).toHaveBeenCalledWith(layout.disc.x, layout.disc.y, 13, 0, Math.PI * 2);
    expect(context.translate).toHaveBeenCalledWith(layout.disc.x - 8, layout.disc.y - 8);
    expect(context.scale).toHaveBeenCalledWith(2 / 3, 2 / 3);
    expect(context.fillText).toHaveBeenCalledWith("Cast from: A Site", layout.castLabel.left, layout.castLabel.top + 8, 30);
    vi.mocked(context.arc).mockClear();
    drawMap(canvas, { ...data, callouts: [{ name: "A Main", u: 0.9, v: 0.6 }] }, { ...route, ability: "turret" });
    const disc = vi.mocked(context.arc).mock.calls.find((call) => call[2] === 13)!;
    expect(disc[0]).toBeLessThan(192);
    vi.stubGlobal("Path2D", undefined);
    vi.mocked(context.lineTo).mockClear();
    drawMap(canvas, data, { ...route, approach: "Missing" });
    expect(context.lineTo).not.toHaveBeenCalled();
    drawMap(canvas, data, undefined, [
      { number: 1, u: 0.1, v: 0.2 }, { number: 2, u: 0.3, v: 0.4 }, { number: 3, u: 0.5, v: 0.6 },
    ]);
    expect(context.fillText).toHaveBeenCalledWith("1", 32, 40);
    expect(context.fillText).toHaveBeenCalledWith("2", 96, 80);
    expect(context.fillText).toHaveBeenCalledWith("3", 160, 120);
    drawMap(canvas, data, undefined, [
      { number: 1, u: 0.5, v: 0.5 }, { number: 2, u: 0.5, v: 0.5 }, { number: 3, u: 0.5, v: 0.5 },
    ]);
    expect(context.fillText).toHaveBeenCalledWith("1", 160, 100);
    expect(context.fillText).toHaveBeenCalledWith("2", 186, 100);
    expect(context.fillText).toHaveBeenCalledWith("3", 134, 100);
    expect(context.lineTo).toHaveBeenCalledWith(160, 100);
    vi.mocked(context.fillText).mockClear();
    vi.mocked(context.lineTo).mockClear();
    drawMap(canvas, data, undefined, [{ number: 2, u: 0.2, v: 0.37 }]);
    expect(context.measureText).toHaveBeenCalledWith("Site A");
    expect(context.fillText).toHaveBeenCalledWith("2", 104, 74);
    expect(Math.hypot(104 - 64, 74 - 60)).toBeGreaterThanOrEqual(24);
    expect(context.lineTo).toHaveBeenCalledWith(64, 74);
    const labels = vi.mocked(context.fillText).mock.calls.map((call) => call[0]);
    expect(labels.indexOf("Site A")).toBeLessThan(labels.indexOf("2"));
    vi.mocked(context.arc).mockClear();
    drawMap(canvas, data, {
      feature: "c",
      text: "Player cast Recon Bolt from A Main in 4 of the 8 defence rounds where they used it before or within 20 s after barriers drop",
    });
    expect(context.arc).toHaveBeenCalledWith(80, 70, 5, 0, Math.PI * 2);
  });

  it.each([["brief-map", false], ["brief-map-print", true], ["map", false]] as const)("layers ability discs and marker leaders on %s", (id, print) => {
    vi.stubGlobal("window", { devicePixelRatio: 1 });
    vi.stubGlobal("Path2D", class {});
    const context = {
      arc: vi.fn(), beginPath: vi.fn(), clearRect: vi.fn(), clip: vi.fn(), fill: vi.fn(), fillRect: vi.fn(),
      fillText: vi.fn(), measureText: vi.fn(() => ({ width: 30 })), moveTo: vi.fn(), lineTo: vi.fn(),
      save: vi.fn(), restore: vi.fn(), scale: vi.fn(), setTransform: vi.fn(), stroke: vi.fn(), translate: vi.fn(),
    } as unknown as CanvasRenderingContext2D;
    const bounds = { width: 320, height: 320 };
    const canvas = {
      id, style: {}, dataset: {}, parentElement: { getBoundingClientRect: () => bounds },
      getBoundingClientRect: () => bounds, getContext: () => context,
    } as unknown as HTMLCanvasElement;
    const data: MapData = {
      map: "testmap", grid: 10, cells: [], sites: [{ letter: "A", u: 0.5, v: 0.5 }],
      zones: [], callouts: [{ name: "Test", u: 0.5, v: 0.5 }],
    };
    drawMap(canvas, data, {
      feature: "c", text: "at Test", ability: "turret",
      layer: { grid: 10, cells: [], spot: { name: "Test", u: 0.5, v: 0.5 }, site: null },
    }, [{ number: 1, u: 0.5, v: 0.5 }, { number: 2, u: 0.5, v: 0.5 }], print);
    const arcs = vi.mocked(context.arc);
    const strokes = vi.mocked(context.stroke);
    const iconIndex = strokes.mock.calls.findIndex((call) => call[0] instanceof Path2D);
    const iconOrder = strokes.mock.invocationCallOrder[iconIndex];
    const discIndex = arcs.mock.calls.findIndex((call, index) => call[2] === 13 && arcs.mock.invocationCallOrder[index] < iconOrder
      && !arcs.mock.calls.slice(index + 1).some((next, offset) => next[2] === 13 && arcs.mock.invocationCallOrder[index + offset + 1] < iconOrder));
    const dotIndex = arcs.mock.calls.findIndex((call) => call[2] === 5);
    const markerIndices = arcs.mock.calls.flatMap((call, index) => call[2] === 11 ? [index] : []);
    const discOrder = arcs.mock.invocationCallOrder[discIndex];
    const dotOrder = arcs.mock.invocationCallOrder[dotIndex];
    const leaderOrders = vi.mocked(context.lineTo).mock.invocationCallOrder;
    expect(discIndex).toBeGreaterThanOrEqual(0);
    expect(dotIndex).toBeGreaterThanOrEqual(0);
    expect(iconIndex).toBeGreaterThanOrEqual(0);
    expect(leaderOrders).toHaveLength(2);
    expect(markerIndices).toHaveLength(2);
    if (id.startsWith("brief")) {
      expect(dotOrder).toBeLessThan(discOrder);
      expect(Math.max(...leaderOrders)).toBeLessThan(discOrder);
    } else {
      expect(discOrder).toBeLessThan(dotOrder);
      expect(discOrder).toBeLessThan(Math.min(...leaderOrders));
    }
    expect(discOrder).toBeLessThan(iconOrder);
    expect(iconOrder).toBeLessThan(arcs.mock.invocationCallOrder[markerIndices[0]]);
    expect(arcs.mock.invocationCallOrder[markerIndices[1]]).toBeLessThan(vi.mocked(context.fillText).mock.invocationCallOrder.at(-1)!);
    vi.unstubAllGlobals();
  });

  it("keeps markers clear of site badges, highlighted site names, and spot labels", () => {
    vi.stubGlobal("window", { devicePixelRatio: 1 });
    const context = {
      arc: vi.fn(),
      beginPath: vi.fn(),
      clearRect: vi.fn(),
      clip: vi.fn(),
      fill: vi.fn(),
      fillRect: vi.fn(),
      fillText: vi.fn(),
      measureText: vi.fn((text: string) => ({ width: text.startsWith("Cast from:") ? 80 : 30 })),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      setTransform: vi.fn(),
      stroke: vi.fn(),
    } as unknown as CanvasRenderingContext2D;
    const canvas = {
      style: { width: "", height: "" },
      parentElement: { getBoundingClientRect: () => ({ width: 320, height: 200 }) },
      getContext: () => context,
    } as unknown as HTMLCanvasElement;
    const data: MapData = {
      map: "testmap", grid: 10, cells: [],
      sites: [{ letter: "A", u: 0.2, v: 0.3 }, { letter: "B", u: 0.8, v: 0.7 }],
      zones: [], callouts: [],
    };

    for (const [letter, u, v] of [["A", 0.2, 0.3], ["B", 0.8, 0.7]] as const) {
      vi.mocked(context.fillText).mockClear();
      vi.mocked(context.lineTo).mockClear();
      drawMap(canvas, data, { site: "A" }, [{ number: 1, u, v }]);
      const marker = vi.mocked(context.fillText).mock.calls.find(([text]) => text === "1")!;
      expect(marker, `${letter} badge`).toBeDefined();
      expect(Math.hypot(marker[1] - u * 320, marker[2] - v * 200)).toBeGreaterThanOrEqual(24);
      expect(context.lineTo).toHaveBeenCalledWith(u * 320, v * 200);
    }

    vi.mocked(context.fillText).mockClear();
    vi.mocked(context.lineTo).mockClear();
    drawMap(canvas, data, { site: "A" }, [{ number: 2, u: 100 / 320, v: 0.3 }]);
    const siteMarker = vi.mocked(context.fillText).mock.calls.find(([text]) => text === "2")!;
    expect(siteMarker).toBeDefined();
    expect(siteMarker.slice(1)).not.toEqual([100, 60]);
    const siteNearestX = Math.max(78, Math.min(siteMarker[1], 114));
    const siteNearestY = Math.max(51.5, Math.min(siteMarker[2], 68.5));
    expect(Math.hypot(siteMarker[1] - siteNearestX, siteMarker[2] - siteNearestY)).toBeGreaterThanOrEqual(11);
    expect(context.lineTo).toHaveBeenCalledWith(100, 60);

    vi.mocked(context.fillText).mockClear();
    vi.mocked(context.lineTo).mockClear();
    drawMap(canvas, data, {
      feature: "c",
      layer: { grid: 64, cells: [], spot: { u: 0.5, v: 0.5, name: "C Garage" }, site: null },
    }, [{ number: 3, u: 195 / 320, v: 0.45 }]);
    const spotMarker = vi.mocked(context.fillText).mock.calls.find(([text]) => text === "3")!;
    const castLabel = vi.mocked(context.fillText).mock.calls.find(([text]) => text === "Cast from: C Garage")!;
    expect(castLabel).toHaveLength(4);
    expect(spotMarker).toBeDefined();
    const nearestX = Math.max(castLabel[1], Math.min(spotMarker[1], castLabel[1] + castLabel[3]!));
    const nearestY = Math.max(castLabel[2] - 8, Math.min(spotMarker[2], castLabel[2] + 8));
    expect(Math.hypot(spotMarker[1] - nearestX, spotMarker[2] - nearestY)).toBeGreaterThanOrEqual(12);
    expect(spotMarker.slice(1)).toEqual([195, 90]);
    expect(context.lineTo).not.toHaveBeenCalled();
  });

  it("draws small layers as count-sized solid dots with labels", () => {
    vi.stubGlobal("window", { devicePixelRatio: 1 });
    const arc = vi.fn();
    const context = {
      arc,
      beginPath: vi.fn(),
      clearRect: vi.fn(),
      clip: vi.fn(),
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
    vi.stubGlobal("document", { createElement: vi.fn() });
    const canvas = {
      width: 0,
      height: 0,
      style: { width: "", height: "" },
      parentElement: { getBoundingClientRect: () => ({ width: 320, height: 200 }) },
      getContext: () => context,
    } as unknown as HTMLCanvasElement;
    const data: MapData = {
      map: "testmap",
      grid: 10,
      cells: [],
      sites: [],
      zones: [],
      callouts: [],
    };

    drawMap(canvas, data, {
      layer: { grid: 64, cells: [[1, 2, 1], [3, 4, 4]], spot: null, site: null },
    });

    expect(context.drawImage).not.toHaveBeenCalled();
    expect(context.filter).toBe("none");
    expect(context.fillText).toHaveBeenCalledWith("1", expect.any(Number), expect.any(Number));
    expect(context.fillText).toHaveBeenCalledWith("4", expect.any(Number), expect.any(Number));
    const radii = arc.mock.calls.map((call) => call[2]);
    expect(radii).toHaveLength(2);
    expect(radii[1]).toBeGreaterThan(radii[0]);
  });
});