import type { MapData, MapLayer } from "./data";
import { abilityColors, abilityIconKind, abilityPaths } from "./icons";

export interface MapHighlight {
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

/** Lay out a route and its labels in canvas pixels. */
export function routeGeometry(width: number, height: number, spot: Point, origin: Point, zoneWidth: number, castWidth: number) {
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
  const disc = { x: spot.x + direction.x * 23, y: spot.y + direction.y * 23 };
  const discBox = { left: disc.x - 13, right: disc.x + 13, top: disc.y - 13, bottom: disc.y + 13 };
  const overlaps = (a: Box, b: Box) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
  const crossesArrow = (box: Box) => {
    let low = 0;
    let high = 1;
    for (const [start, delta, min, max] of [
      [tail.x, tip.x - tail.x, box.left - 7, box.right + 7],
      [tail.y, tip.y - tail.y, box.top - 7, box.bottom + 7],
    ]) {
      if (Math.abs(delta) < 1e-9) {
        if (start < min || start > max) return false;
      } else {
        const first = (min - start) / delta;
        const second = (max - start) / delta;
        low = Math.max(low, Math.min(first, second));
        high = Math.min(high, Math.max(first, second));
      }
    }
    return low <= high;
  };
  const perpendicular = { x: -direction.y, y: direction.x };
  const placeLabel = (anchor: Point, textWidth: number, directions: Point[], occupied: Box[]): Box => {
    const boxWidth = Math.min(textWidth, Math.max(0, width - 8));
    const boxHeight = 16;
    const candidates: Box[] = [];
    for (const extra of [0, 12, 24, 40, 64, 96]) {
      for (const vector of directions) {
        const offset = Math.abs(vector.x) * boxWidth / 2 + Math.abs(vector.y) * boxHeight / 2 + 9 + extra;
        const left = Math.max(4, Math.min(width - 4 - boxWidth, anchor.x + vector.x * offset - boxWidth / 2));
        const top = Math.max(4, Math.min(height - 4 - boxHeight, anchor.y + vector.y * offset - boxHeight / 2));
        candidates.push({ left, right: left + boxWidth, top, bottom: top + boxHeight });
      }
    }
    return candidates.find((box) => !crossesArrow(box) && !occupied.some((other) => overlaps(box, other))) ?? candidates[0];
  };
  const routeLabel = placeLabel(tail, zoneWidth, [
    { x: -direction.x, y: -direction.y }, perpendicular, { x: -perpendicular.x, y: -perpendicular.y },
  ], [discBox]);
  const castLabel = placeLabel(spot, castWidth, [
    perpendicular, { x: -perpendicular.x, y: -perpendicular.y },
  ], [discBox, routeLabel]);
  return { direction, tip, tail, disc, discBox, routeLabel, castLabel };
}

/** Place numbered circles without covering labels, site badges, or other circles. */
export function placeMarkers(
  markers: readonly { u: number; v: number }[],
  labelBoxes: readonly { left: number; right: number; top: number; bottom: number }[],
  width: number,
  height: number,
  siteBadges: readonly { x: number; y: number; radius: number }[] = [],
): ({ x: number; y: number } | null)[] {
  const placed: { x: number; y: number }[] = [];
  const diagonal = Math.SQRT1_2;
  const directions = [[1, 0], [-1, 0], [0, 1], [0, -1], [diagonal, diagonal], [-diagonal, -diagonal], [diagonal, -diagonal], [-diagonal, diagonal]];
  return markers.map((marker) => {
    if (width < 22 || height < 22) return null;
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
      x: Math.max(11, Math.min(width - 11, originX + dx)),
      y: Math.max(11, Math.min(height - 11, originY + dy)),
    })).find(free);
    for (let y = 11; !position && y <= height - 11; y += 1) {
      for (let x = 11; !position && x <= width - 11; x += 1) {
        if (free({ x, y })) position = { x, y };
      }
    }
    if (!position) return null;
    placed.push(position);
    return position;
  });
}

export function drawMap(canvas: HTMLCanvasElement, data: MapData, selected?: MapHighlight, markers: { number: number; u: number; v: number }[] = []): void {
  const bounds = canvas.getBoundingClientRect();
  const width = Math.max(1, bounds.width);
  const height = Math.max(1, bounds.height);
  const pixelRatio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * pixelRatio);
  canvas.height = Math.round(height * pixelRatio);
  const context = canvas.getContext("2d");
  if (!context) {
    return;
  }
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  context.clearRect(0, 0, width, height);
  context.fillStyle = "rgb(16, 16, 18)";
  context.fillRect(0, 0, width, height);
  const labelBoxes: { left: number; right: number; top: number; bottom: number }[] = [];
  const siteBadges: { x: number; y: number; radius: number }[] = [];

  const grid = Math.max(1, data.grid);
  const cellSizeX = width / grid;
  const cellSizeY = height / grid;
  for (const [x, y] of data.cells) {
    context.fillStyle = "#3A3A40";
    context.fillRect(x * cellSizeX, y * cellSizeY, Math.max(1, cellSizeX), Math.max(1, cellSizeY));
  }

  if (selected?.layer) {
    const layer = selected.layer;
    const layerCellX = width / Math.max(1, layer.grid);
    const layerCellY = height / Math.max(1, layer.grid);
    const thresholds = densityThresholds(layer.cells);
    if (mapRenderMode(layer.cells.length) === "dots") {
      context.font = "600 13px Barlow, sans-serif";
      context.textBaseline = "middle";
      for (const [x, y, count] of layer.cells) {
        const thresholdStep = thresholds.findIndex((threshold) => count <= threshold);
        const step = thresholdStep === -1 ? densityColors.length - 1 : thresholdStep;
        const centerX = (x + 0.5) * layerCellX;
        const centerY = (y + 0.5) * layerCellY;
        const radius = Math.max(3, Math.min(10, 2 + Math.sqrt(count) * 1.5));
        context.beginPath();
        context.arc(centerX, centerY, radius, 0, Math.PI * 2);
        context.fillStyle = densityColors[step] ?? densityColors[densityColors.length - 1];
        context.fill();
        const labelOnRight = centerX + radius + 3 < width;
        context.textAlign = labelOnRight ? "left" : "right";
        context.fillStyle = "rgba(244,244,246,.75)";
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
        layerContext.fillStyle = densityColors[step] ?? densityColors[densityColors.length - 1];
        layerContext.fillRect(x * layerCellX, y * layerCellY, Math.max(1, layerCellX), Math.max(1, layerCellY));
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
    context.font = "600 13px Barlow, sans-serif";
    const geometry = origin && layer.spot && spotLabel ? routeGeometry(width, height,
      { x: layer.spot.u * width, y: layer.spot.v * height }, { x: origin.u * width, y: origin.v * height },
      context.measureText(zone).width, context.measureText(spotLabel).width) : undefined;
    if (geometry) {
      const { tail, tip, direction, routeLabel } = geometry;
      const angle = Math.atan2(direction.y, direction.x);
      context.beginPath();
      context.moveTo(tail.x, tail.y);
      context.lineTo(tip.x, tip.y);
      context.strokeStyle = "#FFFFFF";
      context.lineWidth = 2.5;
      context.lineCap = "round";
      context.stroke();
      context.beginPath();
      context.moveTo(tip.x, tip.y);
      context.lineTo(tip.x - 12 * Math.cos(angle - Math.PI / 6), tip.y - 12 * Math.sin(angle - Math.PI / 6));
      context.lineTo(tip.x - 12 * Math.cos(angle + Math.PI / 6), tip.y - 12 * Math.sin(angle + Math.PI / 6));
      context.closePath();
      context.fillStyle = "#FFFFFF";
      context.fill();
      context.font = "600 13px Barlow, sans-serif";
      context.textAlign = "left";
      context.textBaseline = "middle";
      context.fillStyle = "rgba(244,244,246,.75)";
      labelBoxes.push({ left: routeLabel.left - 3, right: routeLabel.right + 3, top: routeLabel.top - 3, bottom: routeLabel.bottom + 3 });
      context.fillText(zone, routeLabel.left, routeLabel.top + 8, routeLabel.right - routeLabel.left);
    }
    if (layer.spot) {
      const spotX = layer.spot.u * width;
      const spotY = layer.spot.v * height;
      context.beginPath();
      context.arc(spotX, spotY, 8, 0, Math.PI * 2);
      context.fillStyle = "#0B0B0D";
      context.fill();
      context.strokeStyle = "#D4FF3F";
      context.lineWidth = 3;
      context.stroke();
      if (selected.ability && typeof Path2D !== "undefined") {
        const kind = abilityIconKind(selected.ability);
        const disc = geometry?.disc ?? { x: spotX + 23, y: spotY };
        context.beginPath();
        context.arc(disc.x, disc.y, 13, 0, Math.PI * 2);
        context.fillStyle = "#0B0B0D";
        context.fill();
        context.save();
        context.translate(disc.x - 8, disc.y - 8);
        context.scale(2 / 3, 2 / 3);
        context.strokeStyle = abilityColors[kind];
        context.lineWidth = 2;
        context.lineCap = "round";
        context.lineJoin = "round";
        context.stroke(new Path2D(abilityPaths[kind]));
        context.restore();
      }
      context.font = "600 13px Barlow, sans-serif";
      context.textAlign = "left";
      context.textBaseline = "bottom";
      context.fillStyle = "rgba(244,244,246,.75)";
      if (geometry && spotLabel) {
        const { castLabel } = geometry;
        labelBoxes.push({ left: castLabel.left - 3, right: castLabel.right + 3, top: castLabel.top - 3, bottom: castLabel.bottom + 3 });
        context.textBaseline = "middle";
        context.fillText(spotLabel, castLabel.left, castLabel.top + 8, castLabel.right - castLabel.left);
      } else if (spotLabel) {
        const labelX = Math.min(width - 4, spotX + 11);
        const labelY = selected.ability ? spotY >= 27 ? spotY - 15 : spotY + 28 : Math.max(12, spotY - 5);
        labelBoxes.push({ left: labelX - 3, right: labelX + context.measureText(spotLabel).width + 3, top: labelY - 13, bottom: labelY + 3 });
        context.fillText(spotLabel, labelX, labelY);
      }
    }
  }

  const targetText = `${selected?.text ?? ""} ${selected?.zone ?? ""}`.toLowerCase();
  const selectedSiteLetters = new Set<string>();
  if (selected?.layer?.site) selectedSiteLetters.add(selected.layer.site.toUpperCase());
  const siteMatch = targetText.match(/\bsite\s+([abc])\b/i);
  if (siteMatch) {
    selectedSiteLetters.add(siteMatch[1].toUpperCase());
  }
  if (selected?.site) selectedSiteLetters.add(selected.site.toUpperCase());
  for (const letter of ["A", "B", "C"]) {
    if (selected?.zone?.toUpperCase().includes(letter)) {
      selectedSiteLetters.add(letter);
    }
  }
  const spotMatch = (selected?.text ?? "").match(/\b(?:from|at)\s+(.+?)(?:\s+by\s+(?:0:20|\d+\s+s)|\s+in\s+\d+(?:\/\d+|\s+of\s+(?:the\s+)?\d+)|\s+early\b|$)/i);
  const selectedSpot = spotMatch?.[1]?.trim().toLowerCase();
  const selectedCallouts = data.callouts.filter((callout) => {
    const name = callout.name?.toLowerCase() ?? "";
    return Boolean(selectedSpot && (name === selectedSpot || selectedSpot.includes(name)));
  });
  const highlightAllZones = selected?.feature === "f";

  for (const callout of data.callouts) {
    const highlighted = selectedCallouts.includes(callout);
    context.beginPath();
    context.arc(callout.u * width, callout.v * height, highlighted ? 5 : 1.8, 0, Math.PI * 2);
    context.fillStyle = highlighted ? "#D4FF3F" : "rgba(244,244,246,.4)";
    context.fill();
  }

  for (const site of data.sites) {
    const letter = site.letter ?? "";
    const highlighted = highlightAllZones || selectedSiteLetters.has(letter);
    siteBadges.push({ x: site.u * width, y: site.v * height, radius: 13 });
    context.beginPath();
    context.arc(site.u * width, site.v * height, 10, 0, Math.PI * 2);
    context.fillStyle = "#2C2C31";
    context.fill();
    if (highlighted) {
      context.beginPath();
      context.arc(site.u * width, site.v * height, 14, 0, Math.PI * 2);
      context.strokeStyle = "#D4FF3F";
      context.lineWidth = 3;
      context.stroke();
      context.font = "600 13px Barlow, sans-serif";
      context.textAlign = "left";
      context.textBaseline = "middle";
      context.fillStyle = "rgba(244,244,246,.75)";
      const label = `Site ${letter}`;
      const labelX = Math.min(width - 42, site.u * width + 17);
      const labelY = site.v * height;
      labelBoxes.push({ left: labelX - 3, right: labelX + context.measureText(label).width + 3, top: labelY - 8.5, bottom: labelY + 8.5 });
      context.fillText(label, labelX, labelY);
    }
    context.fillStyle = "#F4F4F6";
    context.font = "600 13px Barlow, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillText(letter, site.u * width, site.v * height);
  }

  for (const zone of data.zones) {
    if (!zone.name) {
      continue;
    }
    context.font = "600 13px Barlow, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "top";
    context.fillStyle = "rgba(244,244,246,.75)";
    const x = zone.u * width;
    const y = Math.min(height - 15, zone.v * height + 14);
    const textWidth = context.measureText(zone.name).width;
    labelBoxes.push({ left: x - textWidth / 2 - 3, right: x + textWidth / 2 + 3, top: y - 3, bottom: y + 16 });
    context.fillText(zone.name, x, y);
  }
  const positions = placeMarkers(markers, labelBoxes, width, height, siteBadges);
  for (const [index, marker] of markers.entries()) {
    const originX = marker.u * width;
    const originY = marker.v * height;
    const position = positions[index];
    if (!position) continue;
    const { x, y } = position;
    if (x !== originX || y !== originY) {
      context.beginPath();
      context.moveTo(x, y);
      context.lineTo(originX, originY);
      context.strokeStyle = "#D4FF3F";
      context.lineWidth = 2;
      context.stroke();
    }
    context.beginPath();
    context.arc(x, y, 11, 0, Math.PI * 2);
    context.fillStyle = "#D4FF3F";
    context.fill();
    context.strokeStyle = "#D4FF3F";
    context.lineWidth = 2;
    context.stroke();
    context.font = "700 12px Barlow, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillStyle = "#0B0B0D";
    context.fillText(String(marker.number), x, y);
  }
}