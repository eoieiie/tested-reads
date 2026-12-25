import type { MapData, MapLayer } from "./data";
import { abilityColors, abilityIconKind, abilityPaths } from "./icons";
import { silhouetteGeometry } from "./silhouette";

export interface MapHighlight {
  siteShares?: Record<string, number>;
  feature?: string;
  text?: string;
  zone?: string;
  site?: string;
  layer?: MapLayer | null;
  approach?: string;
  ability?: string;
}

/** Resolve a route only when both the callout and cast-from marker exist. */
export function routeCallout(data: MapData, selected?: MapHighlight) {
  if (!selected?.approach || !selected.layer?.spot || !["c", "p_util"].includes(selected.feature ?? "")) return undefined;
  return data.callouts.find((callout) => callout.name?.toLowerCase() === selected.approach?.toLowerCase());
}

export const densityColors = ["rgba(212,255,63,.35)", "rgba(212,255,63,.475)", "rgba(212,255,63,.6)", "rgba(212,255,63,.725)", "rgba(212,255,63,.85)"] as const;

export function mapRenderMode(pointCount: number): "dots" | "heatmap" {
  return pointCount < 10 ? "dots" : "heatmap";
}

export function densityThresholds(cells: [number, number, number][]): number[] {
  const sorted = cells.map((cell) => cell[2]).sort((left, right) => left - right);
  if (!sorted.length) return [];
  const thresholds = densityColors.map((_color, index) => {
    const quantile = (index + 1) / densityColors.length;
    return sorted[Math.max(0, Math.ceil(quantile * sorted.length) - 1)];
  });
  return [...new Set(thresholds)];
}

export function densityLegendLabels(thresholds: number[]): string[] {
  return thresholds.map((threshold, index) => {
    if (thresholds.length === 1) return String(threshold);
    if (index === 0) return threshold === 1 ? "1" : `1–${threshold}`;
    const lower = thresholds[index - 1] + 1;
    if (index === thresholds.length - 1) return `${lower}+`;
    return lower === threshold ? String(threshold) : `${lower}–${threshold}`;
  });
}

type Point = { x: number; y: number };
type Box = { left: number; right: number; top: number; bottom: number };
type Segment = { start: Point; end: Point; padding: number };

/** Map normalized coordinates into the inset brief minimap. */
export function briefMapPoint(point: { u: number; v: number }, width: number, height: number): Point {
  return { x: width * (0.06 + point.u * 0.88), y: height * (0.06 + point.v * 0.88) };
}

/** Keep a brief marker and its adjacent ability disc within the canvas. */
export function briefMarkerPlacement(point: Point, width: number, height: number, margin = 3, direction?: Point) {
  const markerPadding = 12 + margin;
  const iconPadding = 13 + margin;
  const marker = { x: Math.max(markerPadding, Math.min(width - markerPadding, point.x)), y: Math.max(markerPadding, Math.min(height - markerPadding, point.y)) };
  const side = marker.x > width / 2 ? -1 : 1;
  let icon = { x: Math.max(iconPadding, Math.min(width - iconPadding, marker.x + side * 25)),
    y: Math.max(iconPadding, Math.min(height - iconPadding, marker.y)) };
  if (direction && (icon.x - marker.x) * direction.x + (icon.y - marker.y) * direction.y <= 0 && direction.y !== 0) {
    const y = marker.y + Math.sign(direction.y) * 26;
    const xOffset = Math.min(12, Math.abs(direction.y) * 13 / Math.max(Math.abs(direction.x), 0.001));
    const x = marker.x + side * xOffset;
    if (y >= iconPadding && y <= height - iconPadding && x >= iconPadding && x <= width - iconPadding) icon = { x, y };
  }
  return { marker, icon,
    markerBox: { left: marker.x - 12, right: marker.x + 12, top: marker.y - 12, bottom: marker.y + 12 },
    iconBox: { left: icon.x - 13, right: icon.x + 13, top: icon.y - 13, bottom: icon.y + 13 } };
}

/** Clamp a brief label box without changing its size. */
export function briefClampBox(box: Box, width: number, height: number, margin = 3): Box {
  const boxWidth = Math.min(box.right - box.left, width - 2 * margin);
  const boxHeight = Math.min(box.bottom - box.top, height - 2 * margin);
  const left = Math.max(margin, Math.min(width - margin - boxWidth, box.left));
  const top = Math.max(margin, Math.min(height - margin - boxHeight, box.top));
  return { left, right: left + boxWidth, top, bottom: top + boxHeight };
}

/** Keep all three brief route arrow vertices inside the canvas. */
export function briefArrowGeometry(tip: Point, angle: number, width: number, height: number, margin = 3): Point[] {
  return [tip, ...[-1, 1].map((side) => ({ x: tip.x - 12 * Math.cos(angle + side * Math.PI / 6),
    y: tip.y - 12 * Math.sin(angle + side * Math.PI / 6) }))].map((point) => ({
    x: Math.max(margin, Math.min(width - margin, point.x)), y: Math.max(margin, Math.min(height - margin, point.y)),
  }));
}

/** Lay out a route and its labels in canvas pixels. */
export function routeGeometry(width: number, height: number, spot: Point, origin: Point, zoneWidth: number, castWidth: number,
  obstacles: { boxes?: readonly Box[]; segments?: readonly Segment[]; withoutRoute?: boolean; disc?: Point } = {}) {
  const distance = Math.hypot(spot.x - origin.x, spot.y - origin.y);
  let angle = distance ? Math.atan2(spot.y - origin.y, spot.x - origin.x) : spot.x < width / 2 ? Math.PI : 0;
  if (distance < 54) {
    const x = spot.x - Math.cos(angle) * 54;
    const y = spot.y - Math.sin(angle) * 54;
    if (x < 4 || x > width - 4 || y < 4 || y > height - 4) angle += Math.PI;
  }
  const direction = { x: Math.cos(angle), y: Math.sin(angle) };
  const tip = { x: spot.x - direction.x * 10, y: spot.y - direction.y * 10 };
  const tail = distance >= 54 ? origin : { x: tip.x - direction.x * 44.01, y: tip.y - direction.y * 44.01 };
  const disc = obstacles.disc ?? (obstacles.withoutRoute ? { x: spot.x + 23, y: spot.y } : { x: spot.x + direction.x * 23, y: spot.y + direction.y * 23 });
  const discBox = { left: disc.x - 13, right: disc.x + 13, top: disc.y - 13, bottom: disc.y + 13 };
  const overlapArea = (a: Box, b: Box) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left))
    * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const segmentArea = (box: Box, segment: Segment) => {
    const dx = segment.end.x - segment.start.x;
    const dy = segment.end.y - segment.start.y;
    const length = Math.hypot(dx, dy);
    if (!length) return overlapArea(box, { left: segment.start.x - segment.padding, right: segment.start.x + segment.padding,
      top: segment.start.y - segment.padding, bottom: segment.start.y + segment.padding });
    const ux = dx / length * segment.padding;
    const uy = dy / length * segment.padding;
    let polygon = [
      { x: segment.start.x - ux - uy, y: segment.start.y - uy + ux },
      { x: segment.end.x + ux - uy, y: segment.end.y + uy + ux },
      { x: segment.end.x + ux + uy, y: segment.end.y + uy - ux },
      { x: segment.start.x - ux + uy, y: segment.start.y - uy - ux },
    ];
    for (const [axis, edge, sign] of [["x", box.left, 1], ["x", box.right, -1], ["y", box.top, 1], ["y", box.bottom, -1]] as const) {
      const clipped: Point[] = [];
      for (let i = 0; i < polygon.length; i += 1) {
        const a = polygon[i];
        const b = polygon[(i + 1) % polygon.length];
        const insideA = (a[axis] - edge) * sign >= 0;
        const insideB = (b[axis] - edge) * sign >= 0;
        if (insideA) clipped.push(a);
        if (insideA !== insideB) {
          const ratio = (edge - a[axis]) / (b[axis] - a[axis]);
          clipped.push({ x: a.x + (b.x - a.x) * ratio, y: a.y + (b.y - a.y) * ratio });
        }
      }
      polygon = clipped;
    }
    return Math.abs(polygon.reduce((area, point, index) => {
      const next = polygon[(index + 1) % polygon.length];
      return area + point.x * next.y - next.x * point.y;
    }, 0)) / 2;
  };
  const perpendicular = { x: -direction.y, y: direction.x };
  const placeLabel = (anchor: Point, textWidth: number, directions: Point[], occupied: Box[], aroundRing = false): Box => {
    const boxWidth = Math.min(textWidth, Math.max(0, width - 8));
    const boxHeight = 16;
    const candidates: Box[] = [];
    for (const extra of [0, 12, 24, 40, 64, 96]) {
      for (const vector of directions) {
        const offset = Math.abs(vector.x) * boxWidth / 2 + Math.abs(vector.y) * boxHeight / 2 + 9 + extra;
        const left = anchor.x + (aroundRing ? vector.x * (boxWidth / 2 + 14 + extra) : vector.x * offset) - boxWidth / 2;
        const top = anchor.y + (aroundRing ? vector.y * (boxHeight / 2 + 14 + extra) : vector.y * offset) - boxHeight / 2;
        candidates.push({ left, right: left + boxWidth, top, bottom: top + boxHeight });
      }
    }
    const bounds = { left: 4, right: width - 4, top: 4, bottom: height - 4 };
    const segments = [...(obstacles.withoutRoute ? [] : [{ start: tail, end: tip, padding: 7 }]), ...(obstacles.segments ?? [])];
    let best = candidates[0];
    let bestArea = Infinity;
    for (const box of candidates) {
      const area = boxWidth * boxHeight - overlapArea(box, bounds)
        + occupied.reduce((sum, other) => sum + overlapArea(box, other), 0)
        + segments.reduce((sum, segment) => sum + segmentArea(box, segment), 0);
      if (area < 1e-7) return box;
      if (area < bestArea) { best = box; bestArea = area; }
    }
    return best;
  };
  const occupied = [discBox, ...(obstacles.boxes ?? [])];
  const routeLabel = obstacles.withoutRoute ? { left: 0, right: 0, top: 0, bottom: 0 } : placeLabel(tail, zoneWidth, [
    { x: -direction.x, y: -direction.y }, perpendicular, { x: -perpendicular.x, y: -perpendicular.y },
  ], occupied);
  const castLabel = placeLabel(spot, castWidth, [
    { x: 1, y: 1 }, { x: 0, y: 1 }, { x: -1, y: 1 }, { x: -1, y: 0 },
    { x: 1, y: -1 }, { x: 0, y: -1 }, { x: -1, y: -1 }, { x: 1, y: 0 },
  ], obstacles.withoutRoute ? occupied : [...occupied, routeLabel], true);
  return { direction, tip, tail, disc, discBox, routeLabel, castLabel };
}

/** Place numbered circles without covering labels, site badges, or other circles. */
export function placeMarkers(
  markers: readonly { u: number; v: number }[],
  labelBoxes: readonly { left: number; right: number; top: number; bottom: number }[],
  width: number,
  height: number,
  siteBadges: readonly { x: number; y: number; radius: number }[] = [],
  padding = 11,
): ({ x: number; y: number } | null)[] {
  const placed: { x: number; y: number }[] = [];
  const diagonal = Math.SQRT1_2;
  const directions = [[1, 0], [-1, 0], [0, 1], [0, -1], [diagonal, diagonal], [-diagonal, -diagonal], [diagonal, -diagonal], [-diagonal, diagonal]];
  return markers.map((marker) => {
    if (width < 2 * padding || height < 2 * padding) return null;
    const originX = marker.u * width;
    const originY = marker.v * height;
    const offsets = [[0, 0], ...[26, 40].flatMap((distance) => directions.map(([x, y]) => [x * distance, y * distance]))];
    const free = ({ x, y }: { x: number; y: number }): boolean =>
      placed.every((other) => Math.hypot(x - other.x, y - other.y) >= 24)
      && siteBadges.every((badge) => Math.hypot(x - badge.x, y - badge.y) >= 11 + badge.radius)
      && labelBoxes.every((box) => {
        const nearestX = Math.max(box.left, Math.min(x, box.right));
        const nearestY = Math.max(box.top, Math.min(y, box.bottom));
        return Math.hypot(x - nearestX, y - nearestY) >= 11;
      });
    let position = offsets.map(([dx, dy]) => ({
      x: Math.max(padding, Math.min(width - padding, originX + dx)),
      y: Math.max(padding, Math.min(height - padding, originY + dy)),
    })).find(free);
    for (let y = padding; !position && y <= height - padding; y += 1) {
      for (let x = padding; !position && x <= width - padding; x += 1) {
        if (free({ x, y })) position = { x, y };
      }
    }
    if (!position) return null;
    placed.push(position);
    return position;
  });
}

/** The two weights the map labels are drawn in. */
const mapFonts = ["600 13px Barlow", "700 22px Barlow"];

/** Redraw only when the independently sized map area changes materially. */
export function observeMap(canvas: HTMLCanvasElement, data: MapData, selected?: MapHighlight, markers: { number: number; u: number; v: number }[] = [], printCanvas?: HTMLCanvasElement, printDrawSize?: number): ResizeObserver {
  const area = canvas.parentElement!;
  let { width, height } = area.getBoundingClientRect();
  let pixelRatio = window.devicePixelRatio || 1;
  const printMedia = printCanvas && printDrawSize !== undefined ? window.matchMedia("print") : undefined;
  const redrawPrint = () => {
    if (printCanvas) drawMap(printCanvas, data, selected, markers, true, printMedia?.matches ? printDrawSize : undefined);
  };
  const beforePrint = () => {
    if (printCanvas) drawMap(printCanvas, data, selected, markers, true, printDrawSize);
  };
  drawMap(canvas, data, selected, markers);
  redrawPrint();
  // Canvas text keeps the font it was drawn with, so draw once more when Barlow arrives after the map.
  // When it never arrives the first drawing stays.
  const fonts = canvas.ownerDocument?.fonts;
  if (fonts && !mapFonts.every((font) => fonts.check(font))) {
    Promise.all(mapFonts.map((font) => fonts.load(font))).then(() => {
      if (!canvas.isConnected) return;
      drawMap(canvas, data, selected, markers);
      redrawPrint();
    }, () => undefined);
  }
  const observer = new ResizeObserver(() => {
    const bounds = area.getBoundingClientRect();
    if (bounds.width <= 0 || bounds.height <= 0) return;
    const nextPixelRatio = window.devicePixelRatio || 1;
    if (Math.abs(bounds.width - width) < 1 && Math.abs(bounds.height - height) < 1 && nextPixelRatio === pixelRatio) return;
    width = bounds.width;
    height = bounds.height;
    pixelRatio = nextPixelRatio;
    drawMap(canvas, data, selected, markers);
    redrawPrint();
  });
  observer.observe(area);
  if (printMedia) {
    printMedia.addEventListener("change", redrawPrint);
    window.addEventListener("beforeprint", beforePrint);
    window.addEventListener("afterprint", redrawPrint);
    const disconnect = observer.disconnect.bind(observer);
    observer.disconnect = () => {
      printMedia.removeEventListener("change", redrawPrint);
      window.removeEventListener("beforeprint", beforePrint);
      window.removeEventListener("afterprint", redrawPrint);
      disconnect();
    };
  }
  return observer;
}

export function drawMap(canvas: HTMLCanvasElement, data: MapData, selected?: MapHighlight, markers: { number: number; u: number; v: number }[] = [], print = false, printDrawSize?: number): void {
  const colors = print ? {
    background: "#F2F3EF", cells: "#D1D4CD", label: "rgb(17,17,20)", muted: "#6B6B73", accent: "#4D7C0F",
    site: "#2C2C31", siteText: "#F4F4F6", marker: "#FFFFFF", arrow: "rgb(17,17,20)",
    density: ["rgba(77,124,15,.35)", "rgba(77,124,15,.475)", "rgba(77,124,15,.6)", "rgba(77,124,15,.725)", "rgba(77,124,15,.85)"],
  } : {
    background: "rgb(16, 16, 18)", cells: "#3A3A40", label: "rgba(244,244,246,.75)", muted: "rgba(244,244,246,.4)", accent: "#D4FF3F",
    site: "#2C2C31", siteText: "#F4F4F6", marker: "#0B0B0D", arrow: "#FFFFFF", density: densityColors,
  };
  const printAbilityColors: typeof abilityColors = {
    scan: "rgb(23,98,142)", drone: "rgb(23,98,142)", camera: "rgb(23,98,142)", alarm: "rgb(135,80,0)", turret: "rgb(135,80,0)", tripwire: "rgb(135,80,0)", area: "rgb(135,80,0)",
    suppress: "rgb(101,64,146)", flash: "rgb(101,64,146)", wall: "#515B65", smoke: "#515B65", heal: "#176D50", weak: "rgb(69,69,76)", route: "rgb(23,98,142)", scope: "rgb(135,80,0)", unknown: "#515B65",
  };
  const bounds = canvas.parentElement!.getBoundingClientRect();
  const width = Math.max(1, printDrawSize ?? bounds.width);
  const height = Math.max(1, printDrawSize ?? bounds.height);
  const brief = canvas.id === "brief-map" || canvas.id === "brief-map-print";
  const mapPoint = (point: { u: number; v: number }) => brief ? briefMapPoint(point, width, height) : { x: point.u * width, y: point.v * height };
  const insetX = brief ? width * 0.06 : 0;
  const insetY = brief ? height * 0.06 : 0;
  const mapWidth = width - 2 * insetX;
  const mapHeight = height - 2 * insetY;
  const pixelRatio = printDrawSize === undefined ? window.devicePixelRatio || 1 : Math.max(3, window.devicePixelRatio || 1);
  if (printDrawSize !== undefined) canvas.dataset.drawSize = String(width);
  canvas.style.width = `${width}px`;
  canvas.style.height = `${height}px`;
  canvas.width = printDrawSize === undefined ? Math.round(width * pixelRatio) : Math.ceil(width * pixelRatio);
  canvas.height = printDrawSize === undefined ? Math.round(height * pixelRatio) : Math.ceil(height * pixelRatio);
  const canvasBounds = brief ? canvas.getBoundingClientRect() : undefined;
  const scaleX = canvasBounds?.width ? canvasBounds.width / width : 1;
  const scaleY = canvasBounds?.height ? canvasBounds.height / height : 1;
  const margin = 3.5 / Math.min(1, scaleX, scaleY);
  const context = canvas.getContext("2d");
  if (!context) {
    return;
  }
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  context.clearRect(0, 0, width, height);
  context.fillStyle = colors.background;
  context.fillRect(0, 0, width, height);
  const labelBoxes: { left: number; right: number; top: number; bottom: number }[] = [];
  const siteBadges = data.sites.map((site) => ({ ...mapPoint(site), radius: 14 }));
  const targetText = `${selected?.text ?? ""} ${selected?.zone ?? ""}`.toLowerCase();
  const selectedSiteLetters = new Set<string>();
  if (selected?.layer?.site) selectedSiteLetters.add(selected.layer.site.toUpperCase());
  const siteMatch = targetText.match(/\bsite\s+([abc])\b/i);
  if (siteMatch) selectedSiteLetters.add(siteMatch[1].toUpperCase());
  if (selected?.site) selectedSiteLetters.add(selected.site.toUpperCase());
  for (const letter of ["A", "B", "C"]) {
    if (selected?.zone?.toUpperCase().includes(letter)) selectedSiteLetters.add(letter);
  }
  const highlightAllZones = selected?.feature === "f";
  context.font = "600 13px Barlow, sans-serif";
  for (const site of data.sites) {
    const letter = site.letter ?? "";
    if (highlightAllZones || selectedSiteLetters.has(letter)) {
      const point = mapPoint(site);
      const x = Math.min(width - 42, point.x + 17);
      const y = point.y;
      labelBoxes.push({ left: x - 3, right: x + context.measureText(`Site ${letter}`).width + 3, top: y - 8.5, bottom: y + 8.5 });
    }
  }
  for (const zone of data.zones) {
    if (!zone.name) continue;
    if (selected?.siteShares && data.sites.some((site) => zone.name?.toLowerCase() === `site ${site.letter?.toLowerCase()}`)) continue;
    const point = mapPoint(zone);
    const x = point.x;
    const y = Math.min(height - 15, point.y + 14);
    const textWidth = context.measureText(zone.name).width;
    labelBoxes.push({ left: x - textWidth / 2 - 3, right: x + textWidth / 2 + 3, top: y - 3, bottom: y + 16 });
  }
  const spot = selected?.layer?.spot;
  if (spot && !["c", "p_util"].includes(selected?.feature ?? "")) {
    const spotLabel = spot.name;
    const point = mapPoint(spot);
    const x = Math.min(width - 4, point.x + 11);
    const spotY = point.y;
    const y = selected?.ability ? spotY >= 27 ? spotY - 15 : spotY + 28 : Math.max(12, spotY - 5);
    labelBoxes.push({ left: x - 3, right: x + context.measureText(spotLabel).width + 3, top: y - 13, bottom: y + 3 });
  }
  const mappedMarkers = brief ? markers.map((marker) => {
    const point = mapPoint(marker);
    return { u: point.x / width, v: point.y / height };
  }) : markers;
  const positions = placeMarkers(mappedMarkers, labelBoxes, width, height, siteBadges, brief ? 12 + margin : 11);
  const markerBoxes = positions.flatMap((position) => position ? [{
    left: position.x - 12, right: position.x + 12, top: position.y - 12, bottom: position.y + 12,
  }] : []);
  const markerSegments = positions.flatMap((position, index) => position ? [{
    start: position, end: mapPoint(markers[index]), padding: 1,
  }] : []);
  const siteBoxes = siteBadges.map(({ x, y }) => ({ left: x - 16, right: x + 16, top: y - 16, bottom: y + 16 }));
  let drawBriefAbility: (() => void) | undefined;

  const geometry = silhouetteGeometry(data, mapWidth, mapHeight, insetX, insetY);
  context.fillStyle = colors.cells;
  context.fill(geometry.outline, "evenodd");
  context.save();
  context.clip(geometry.outline, "evenodd");
  const siteColors = print ? ["77,124,15", "23,98,142", "135,80,0"] : ["212,255,63", "91,184,210", "222,153,95"];
  geometry.regions.forEach((region, index) => {
    const share = selected?.siteShares?.[data.sites[index].letter ?? ""];
    const alpha = share === undefined ? 0.1 : 0.15 + 0.4 * Math.max(0, Math.min(1, share));
    context.fillStyle = `rgba(${share === undefined ? siteColors[index % siteColors.length] : print ? "77,124,15" : "212,255,63"},${alpha})`;
    context.fill(region);
  });
  context.restore();
  context.strokeStyle = print ? "rgba(17,17,20,.35)" : "rgba(244,244,246,.35)";
  context.lineWidth = 1.5;
  context.stroke(geometry.outline);

  if (selected?.layer) {
    const layer = selected.layer;
    const layerCellX = mapWidth / Math.max(1, layer.grid);
    const layerCellY = mapHeight / Math.max(1, layer.grid);
    const thresholds = densityThresholds(layer.cells);
    if (mapRenderMode(layer.cells.length) === "dots") {
      context.font = "600 13px Barlow, sans-serif";
      context.textBaseline = "middle";
      for (const [x, y, count] of layer.cells) {
        const thresholdStep = thresholds.findIndex((threshold) => count <= threshold);
        const step = thresholdStep === -1 ? densityColors.length - 1 : thresholdStep;
        const centerX = insetX + (x + 0.5) * layerCellX;
        const centerY = insetY + (y + 0.5) * layerCellY;
        const radius = Math.max(3, Math.min(10, 2 + Math.sqrt(count) * 1.5));
        context.beginPath();
        context.arc(centerX, centerY, radius, 0, Math.PI * 2);
        context.fillStyle = colors.density[step] ?? colors.density[colors.density.length - 1];
        context.fill();
        const labelOnRight = centerX + radius + 3 < width;
        context.textAlign = labelOnRight ? "left" : "right";
        context.fillStyle = colors.label;
        context.fillText(String(count), labelOnRight ? centerX + radius + 3 : centerX - radius - 3, centerY);
      }
    } else {
      const layerCanvas = document.createElement("canvas");
      layerCanvas.width = canvas.width;
      layerCanvas.height = canvas.height;
      const layerContext = layerCanvas.getContext("2d");
      layerContext?.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
      for (const [x, y, count] of layer.cells) {
        const thresholdStep = thresholds.findIndex((threshold) => count <= threshold);
        const step = thresholdStep === -1 ? densityColors.length - 1 : thresholdStep;
        if (!layerContext) break;
        layerContext.fillStyle = colors.density[step] ?? colors.density[colors.density.length - 1];
        layerContext.fillRect(insetX + x * layerCellX, insetY + y * layerCellY, Math.max(1, layerCellX), Math.max(1, layerCellY));
      }
      if (layerContext && layer.cells.length) {
        context.save();
        context.globalAlpha = 0.95;
        context.filter = `blur(${Math.min(layerCellX, layerCellY) * 1.2}px)`;
        context.drawImage(layerCanvas, 0, 0, width, height);
        context.restore();
      }
    }
    const origin = routeCallout(data, selected);
    const zone = selected.approach ?? origin?.name ?? "";
    const spotLabel = layer.spot && (["c", "p_util"].includes(selected.feature ?? "") ? `Cast from: ${layer.spot.name}` : layer.spot.name);
    const markerIndex = layer.spot ? markers.findIndex((marker) => marker.u === layer.spot!.u && marker.v === layer.spot!.v) : -1;
    const spotPoint = layer.spot ? (brief && markerIndex >= 0 ? positions[markerIndex] ?? mapPoint(layer.spot) : mapPoint(layer.spot)) : undefined;
    const drawnSpot = brief && spotPoint ? briefMarkerPlacement(spotPoint, width, height, margin).marker : spotPoint;
    context.font = "600 13px Barlow, sans-serif";
    const initialGeometry = drawnSpot && spotLabel && (origin || ["c", "p_util"].includes(selected.feature ?? "")) ? routeGeometry(width, height,
      drawnSpot, origin ? mapPoint(origin) : drawnSpot,
      context.measureText(zone).width, context.measureText(spotLabel).width,
      { boxes: [...labelBoxes, ...siteBoxes, ...markerBoxes], segments: markerSegments, withoutRoute: !origin }) : undefined;
    const placement = brief && drawnSpot ? briefMarkerPlacement(drawnSpot, width, height, margin, origin ? initialGeometry?.direction : undefined) : undefined;
    const geometry = placement && initialGeometry && drawnSpot && spotLabel ? routeGeometry(width, height,
      drawnSpot, origin ? mapPoint(origin) : drawnSpot,
      context.measureText(zone).width, context.measureText(spotLabel).width,
      { boxes: [...labelBoxes, ...siteBoxes, ...markerBoxes], segments: markerSegments, withoutRoute: !origin, disc: placement.icon }) : initialGeometry;
    if (geometry && origin) {
      const { tail, tip, direction, routeLabel } = geometry;
      const angle = Math.atan2(direction.y, direction.x);
      const arrow = brief ? briefArrowGeometry(tip, angle, width, height, margin) : [tip,
        { x: tip.x - 12 * Math.cos(angle - Math.PI / 6), y: tip.y - 12 * Math.sin(angle - Math.PI / 6) },
        { x: tip.x - 12 * Math.cos(angle + Math.PI / 6), y: tip.y - 12 * Math.sin(angle + Math.PI / 6) }];
      context.beginPath();
      context.moveTo(tail.x, tail.y);
      context.lineTo(arrow[0].x, arrow[0].y);
      context.strokeStyle = colors.arrow;
      context.lineWidth = 2.5;
      context.lineCap = "round";
      context.stroke();
      context.beginPath();
      context.moveTo(arrow[0].x, arrow[0].y);
      context.lineTo(arrow[1].x, arrow[1].y);
      context.lineTo(arrow[2].x, arrow[2].y);
      context.closePath();
      context.fillStyle = colors.arrow;
      context.fill();
      context.font = "600 13px Barlow, sans-serif";
      context.textAlign = "left";
      context.textBaseline = "middle";
      context.fillStyle = colors.label;
      const label = brief ? briefClampBox(routeLabel, width, height, margin) : routeLabel;
      labelBoxes.push({ left: label.left - 3, right: label.right + 3, top: label.top - 3, bottom: label.bottom + 3 });
      context.fillText(zone, label.left, label.top + 8, label.right - label.left);
    }
    if (drawnSpot) {
      const spotX = drawnSpot.x;
      const spotY = drawnSpot.y;
      context.beginPath();
      context.arc(spotX, spotY, 8, 0, Math.PI * 2);
      context.fillStyle = colors.marker;
      context.fill();
      context.strokeStyle = colors.accent;
      context.lineWidth = 3;
      context.stroke();
      if (selected.ability && typeof Path2D !== "undefined") {
        const kind = abilityIconKind(selected.ability);
        const disc = geometry?.disc ?? placement?.icon ?? { x: spotX + 23, y: spotY };
        const drawAbility = () => {
          context.beginPath();
          context.arc(disc.x, disc.y, 13, 0, Math.PI * 2);
          context.fillStyle = colors.marker;
          context.fill();
          context.save();
          context.translate(disc.x - 8, disc.y - 8);
          context.scale(2 / 3, 2 / 3);
          context.strokeStyle = print ? printAbilityColors[kind] : abilityColors[kind];
          context.lineWidth = 2;
          context.lineCap = "round";
          context.lineJoin = "round";
          context.stroke(new Path2D(abilityPaths[kind]));
          context.restore();
        };
        if (brief) drawBriefAbility = drawAbility;
        else drawAbility();
        if (placement) markerBoxes.push(placement.iconBox);
      }
      context.font = "600 13px Barlow, sans-serif";
      context.textAlign = "left";
      context.textBaseline = "bottom";
      context.fillStyle = colors.label;
      if (geometry && spotLabel) {
        const castLabel = brief ? briefClampBox(geometry.castLabel, width, height, margin) : geometry.castLabel;
        labelBoxes.push({ left: castLabel.left - 3, right: castLabel.right + 3, top: castLabel.top - 3, bottom: castLabel.bottom + 3 });
        context.textBaseline = "middle";
        context.fillText(spotLabel, castLabel.left, castLabel.top + 8, castLabel.right - castLabel.left);
      } else if (spotLabel) {
        const labelX = Math.min(width - 4, spotX + 11);
        const labelY = selected.ability ? spotY >= 27 ? spotY - 15 : spotY + 28 : Math.max(12, spotY - 5);
        const label = brief ? briefClampBox({ left: labelX, right: labelX + context.measureText(spotLabel).width, top: labelY - 13, bottom: labelY + 3 }, width, height, margin) : undefined;
        if (label) {
          labelBoxes.push({ left: label.left - 3, right: label.right + 3, top: label.top - 3, bottom: label.bottom + 3 });
          context.fillText(spotLabel, label.left, label.bottom - 3, label.right - label.left);
        } else {
          labelBoxes.push({ left: labelX - 3, right: labelX + context.measureText(spotLabel).width + 3, top: labelY - 13, bottom: labelY + 3 });
          context.fillText(spotLabel, labelX, labelY);
        }
      }
    }
  }

  const spotMatch = (selected?.text ?? "").match(/\b(?:from|at)\s+(.+?)(?:\s+by\s+(?:0:20|\d+\s+s)|\s+in\s+\d+(?:\/\d+|\s+of\s+(?:the\s+)?\d+)|\s+early\b|$)/i);
  const selectedSpot = spotMatch?.[1]?.trim().toLowerCase();
  const selectedCallouts = data.callouts.filter((callout) => {
    const name = callout.name?.toLowerCase() ?? "";
    return Boolean(selectedSpot && (name === selectedSpot || selectedSpot.includes(name)));
  });

  for (const callout of data.callouts) {
    const highlighted = selectedCallouts.includes(callout);
    const point = mapPoint(callout);
    context.beginPath();
    context.arc(point.x, point.y, highlighted ? 5 : 1.8, 0, Math.PI * 2);
    context.fillStyle = highlighted ? colors.accent : colors.muted;
    context.fill();
  }

  for (const site of data.sites) {
    const letter = site.letter ?? "";
    const highlighted = highlightAllZones || selectedSiteLetters.has(letter);
    const hasShare = selected?.siteShares && letter in selected.siteShares;
    const point = mapPoint(site);
    context.beginPath();
    context.arc(point.x, point.y, 14, 0, Math.PI * 2);
    context.fillStyle = colors.site;
    context.fill();
    if (highlighted) {
      context.beginPath();
      context.arc(point.x, point.y, 14, 0, Math.PI * 2);
      context.strokeStyle = colors.accent;
      context.lineWidth = 3;
      context.stroke();
    }
    context.fillStyle = colors.siteText;
    context.font = "700 22px Barlow, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillText(letter, point.x, point.y);
    if (highlighted || selected?.siteShares) {
      context.font = "600 13px Barlow, sans-serif";
      context.textAlign = "left";
      context.textBaseline = "middle";
      context.fillStyle = colors.label;
      const label = `Site ${letter}`;
      const share = hasShare ? `${Math.round(selected!.siteShares![letter] * 100)}% of plants` : "";
      const labelWidth = Math.max(context.measureText(label).width, share ? context.measureText(share).width : 0);
      const labelX = !hasShare ? Math.min(width - 42, point.x + 17)
        : point.x + 18 + labelWidth <= width ? point.x + 18 : Math.max(0, point.x - 18 - labelWidth);
      const labelY = hasShare ? Math.min(point.y, height - 30) : point.y;
      context.fillText(label, labelX, labelY);
      if (hasShare) {
        context.font = "600 12px Barlow, sans-serif";
        context.fillText(share, labelX, labelY + 20);
      }
    }
  }

  for (const zone of data.zones) {
    if (!zone.name) {
      continue;
    }
    if (selected?.siteShares && data.sites.some((site) => zone.name?.toLowerCase() === `site ${site.letter?.toLowerCase()}`)) continue;
    context.font = "600 13px Barlow, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "top";
    context.fillStyle = colors.label;
    const point = mapPoint(zone);
    const x = point.x;
    const y = Math.min(height - 15, point.y + 14);
    context.fillText(zone.name, x, y);
  }
  const drawLeader = (marker: { u: number; v: number }, index: number) => {
    const { x: originX, y: originY } = mapPoint(marker);
    const position = positions[index];
    if (!position) return;
    const { x, y } = position;
    if (x !== originX || y !== originY) {
      context.beginPath();
      context.moveTo(x, y);
      context.lineTo(originX, originY);
      context.strokeStyle = colors.accent;
      context.lineWidth = 2;
      context.stroke();
    }
  };
  if (brief) {
    for (const [index, marker] of markers.entries()) drawLeader(marker, index);
    drawBriefAbility?.();
  }
  for (const [index, marker] of markers.entries()) {
    const position = positions[index];
    if (!position) continue;
    if (!brief) drawLeader(marker, index);
    const { x, y } = position;
    context.beginPath();
    context.arc(x, y, 11, 0, Math.PI * 2);
    context.fillStyle = colors.accent;
    context.fill();
    context.strokeStyle = colors.accent;
    context.lineWidth = 2;
    context.stroke();
    context.font = "700 12px Barlow, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillStyle = colors.marker;
    context.fillText(String(marker.number), x, y);
  }
  if (brief) canvas.dataset.markerBoxes = JSON.stringify(markerBoxes.map((box) => ({
    left: box.left * scaleX, right: box.right * scaleX, top: box.top * scaleY, bottom: box.bottom * scaleY,
  })));
}