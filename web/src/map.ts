import type { MapData, MapLayer } from "./data";

export interface MapHighlight {
  feature?: string;
  text?: string;
  zone?: string;
  site?: string;
  layer?: MapLayer | null;
}

export function drawMap(canvas: HTMLCanvasElement, data: MapData, selected?: MapHighlight): void {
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
  context.fillStyle = "#f1f3f4";
  context.fillRect(0, 0, width, height);

  const grid = Math.max(1, data.grid);
  const cellSizeX = width / grid;
  const cellSizeY = height / grid;
  const maxCount = Math.max(1, ...data.cells.map((cell) => cell[2]));
  for (const [x, y, count] of data.cells) {
    const opacity = 0.07 + (count / maxCount) * 0.32;
    context.fillStyle = `rgba(94, 105, 112, ${opacity})`;
    context.fillRect(x * cellSizeX, y * cellSizeY, Math.max(1, cellSizeX), Math.max(1, cellSizeY));
  }

  if (selected?.layer) {
    const layer = selected.layer;
    const layerCellX = width / Math.max(1, layer.grid);
    const layerCellY = height / Math.max(1, layer.grid);
    const maxLayerCount = Math.max(1, ...layer.cells.map((cell) => cell[2]));
    for (const [x, y, count] of layer.cells) {
      const opacity = 0.18 + (count / maxLayerCount) * 0.48;
      context.fillStyle = `rgba(196, 72, 81, ${opacity})`;
      context.fillRect(x * layerCellX, y * layerCellY, Math.max(1, layerCellX), Math.max(1, layerCellY));
    }
    if (layer.spot) {
      context.beginPath();
      context.arc(layer.spot.u * width, layer.spot.v * height, 7, 0, Math.PI * 2);
      context.strokeStyle = "#8d2730";
      context.lineWidth = 2;
      context.stroke();
    }
  }

  const targetText = `${selected?.text ?? ""} ${selected?.zone ?? ""}`.toLowerCase();
  const selectedSiteLetters = new Set<string>();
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
  const spotMatch = (selected?.text ?? "").match(/\bat\s+(.+?)(?:\s+by\s+0:20|\s+in\s+\d+\/\d+|$)/i);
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
    context.fillStyle = highlighted ? "#335d69" : "rgba(65, 75, 81, 0.38)";
    context.fill();
  }

  for (const site of data.sites) {
    const letter = site.letter ?? "";
    const highlighted = highlightAllZones || selectedSiteLetters.has(letter);
    const color = letter === "A" ? "#c44851" : letter === "B" ? "#3975a8" : "#27825d";
    context.beginPath();
    context.arc(site.u * width, site.v * height, 10, 0, Math.PI * 2);
    context.fillStyle = color;
    context.fill();
    if (highlighted) {
      context.beginPath();
      context.arc(site.u * width, site.v * height, 14, 0, Math.PI * 2);
      context.strokeStyle = "#335d69";
      context.lineWidth = 2;
      context.stroke();
    }
    context.fillStyle = "#ffffff";
    context.font = "600 11px system-ui, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillText(letter, site.u * width, site.v * height);
  }

  for (const zone of data.zones) {
    if (!zone.name) {
      continue;
    }
    context.font = "11px system-ui, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "top";
    context.fillStyle = "#3e474c";
    context.fillText(zone.name, zone.u * width, Math.min(height - 15, zone.v * height + 14));
  }
}