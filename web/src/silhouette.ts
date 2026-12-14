import type { MapData } from "./data";

type Point = { x: number; y: number };
type Site = { u: number; v: number };
type Geometry = { outline: Path2D; regions: Path2D[] };

/** Remove disconnected regions below 0.6% of the total filled area. */
export function removeSmallComponents(mask: Uint8Array, width: number, height: number): Uint8Array {
  const result = mask.slice();
  const visited = new Uint8Array(mask.length);
  const minimum = mask.reduce((sum, value) => sum + (value ? 1 : 0), 0) * 0.006;
  for (let start = 0; start < mask.length; start++) {
    if (!mask[start] || visited[start]) continue;
    const component = [start];
    visited[start] = 1;
    for (let i = 0; i < component.length; i++) {
      const current = component[i];
      const x = current % width;
      const y = Math.floor(current / width);
      for (const [dx, dy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) {
        const nx = x + dx;
        const ny = y + dy;
        const next = ny * width + nx;
        if (nx >= 0 && nx < width && ny >= 0 && ny < height && mask[next] && !visited[next]) {
          visited[next] = 1;
          component.push(next);
        }
      }
    }
    if (component.length < minimum) for (const index of component) result[index] = 0;
  }
  return result;
}

/** Trace all mask boundaries using marching squares, including holes. */
export function traceOutline(mask: Uint8Array, width: number, height: number): Point[][] {
  const edges: Record<number, number[][]> = {
    1: [[3, 0]], 2: [[0, 1]], 3: [[3, 1]], 4: [[1, 2]], 5: [[3, 0], [1, 2]],
    6: [[0, 2]], 7: [[3, 2]], 8: [[2, 3]], 9: [[0, 2]], 10: [[0, 1], [2, 3]],
    11: [[1, 2]], 12: [[3, 1]], 13: [[0, 1]], 14: [[3, 0]],
  };
  const neighbors = new Map<string, string[]>();
  const filled = (x: number, y: number) => x >= 0 && x < width && y >= 0 && y < height && mask[y * width + x] ? 1 : 0;
  for (let y = -1; y < height; y++) for (let x = -1; x < width; x++) {
    const code = filled(x, y) | filled(x + 1, y) << 1 | filled(x + 1, y + 1) << 2 | filled(x, y + 1) << 3;
    const points = [`${2 * x + 2},${2 * y + 1}`, `${2 * x + 3},${2 * y + 2}`,
      `${2 * x + 2},${2 * y + 3}`, `${2 * x + 1},${2 * y + 2}`];
    for (const [a, b] of edges[code] ?? []) {
      for (const [from, to] of [[points[a], points[b]], [points[b], points[a]]]) {
        const list = neighbors.get(from) ?? [];
        list.push(to);
        neighbors.set(from, list);
      }
    }
  }
  const outlines: Point[][] = [];
  while (neighbors.size) {
    const start = neighbors.keys().next().value as string;
    let current = start;
    const outline: Point[] = [];
    do {
      const [x, y] = current.split(",").map(Number);
      outline.push({ x: x / 2, y: y / 2 });
      const next = neighbors.get(current)![0];
      for (const [from, to] of [[current, next], [next, current]]) {
        const list = neighbors.get(from)!;
        list.splice(list.indexOf(to), 1);
        if (!list.length) neighbors.delete(from);
      }
      current = next;
    } while (current !== start);
    outlines.push(outline);
  }
  return outlines;
}

/** Simplify a closed outline with Ramer–Douglas–Peucker. */
export function simplifyOutline(points: Point[], tolerance: number): Point[] {
  if (points.length < 4) return points.slice();
  const simplify = (part: Point[]): Point[] => {
    const first = part[0];
    const last = part[part.length - 1];
    const dx = last.x - first.x;
    const dy = last.y - first.y;
    const length = dx * dx + dy * dy;
    let max = tolerance * tolerance;
    let split = 0;
    for (let i = 1; i < part.length - 1; i++) {
      const t = length ? Math.max(0, Math.min(1, ((part[i].x - first.x) * dx + (part[i].y - first.y) * dy) / length)) : 0;
      const distance = (part[i].x - first.x - t * dx) ** 2 + (part[i].y - first.y - t * dy) ** 2;
      if (distance > max) { max = distance; split = i; }
    }
    if (!split) return [first, last];
    return [...simplify(part.slice(0, split + 1)).slice(0, -1), ...simplify(part.slice(split))];
  };
  let opposite = 1;
  for (let i = 2; i < points.length; i++) {
    if ((points[i].x - points[0].x) ** 2 + (points[i].y - points[0].y) ** 2
      > (points[opposite].x - points[0].x) ** 2 + (points[opposite].y - points[0].y) ** 2) opposite = i;
  }
  return [...simplify(points.slice(0, opposite + 1)).slice(0, -1), ...simplify([...points.slice(opposite), points[0]]).slice(0, -1)];
}

/** Return the nearest site index, or -1 in the pipeline's mid band. */
export function siteForPoint(u: number, v: number, sites: Site[]): number {
  const distances = sites.map((site, index) => ({ index, distance: Math.hypot(u - site.u, v - site.v) }))
    .sort((a, b) => a.distance - b.distance || a.index - b.index);
  if (!distances.length) return -1;
  if (distances.length > 1 && (!distances[1].distance || Math.sqrt(distances[0].distance / distances[1].distance) > 0.8)) return -1;
  return distances[0].index;
}

const masks = new WeakMap<MapData, { mask: Uint8Array; size: number; padding: number; outlines: Point[][] }>();
const paths = new WeakMap<MapData, Map<string, Geometry>>();

/** Rasterise occupied cells, blur and threshold their alpha, and cache cleaned contours. */
export function silhouetteMask(data: MapData) {
  const existing = masks.get(data);
  if (existing) return existing;
  const scale = 2;
  const padding = 8;
  const size = Math.max(1, data.grid) * scale + padding * 2;
  const source = document.createElement("canvas");
  source.width = source.height = size;
  const context = source.getContext("2d")!;
  context.beginPath();
  for (const [x, y, count] of data.cells) {
    if (count < 2) continue;
    context.moveTo(padding + (x + 0.5) * scale + 1.3 * scale, padding + (y + 0.5) * scale);
    context.arc(padding + (x + 0.5) * scale, padding + (y + 0.5) * scale, 1.3 * scale, 0, Math.PI * 2);
  }
  context.fill();
  const blurred = document.createElement("canvas");
  blurred.width = blurred.height = size;
  const blur = blurred.getContext("2d")!;
  blur.filter = `blur(${scale}px)`;
  blur.drawImage(source, 0, 0);
  const pixels = blur.getImageData(0, 0, size, size).data;
  const alpha = new Uint8Array(size * size);
  for (let i = 0; i < alpha.length; i++) alpha[i] = pixels[i * 4 + 3] >= 64 ? 1 : 0;
  const mask = removeSmallComponents(alpha, size, size);
  const outlines = traceOutline(mask, size, size).map((outline) => simplifyOutline(outline, 0.6 * scale));
  const result = { mask, size, padding, outlines };
  masks.set(data, result);
  return result;
}

/** Build and cache smoothed canvas paths and nearest-site regions for a map size. */
export function silhouetteGeometry(data: MapData, width: number, height: number, insetX: number, insetY: number): Geometry {
  let sizes = paths.get(data);
  if (!sizes) { sizes = new Map(); paths.set(data, sizes); }
  const key = `${width},${height},${insetX},${insetY}`;
  const cached = sizes.get(key);
  if (cached) return cached;
  const { outlines, padding } = silhouetteMask(data);
  const scale = Math.max(1, data.grid) * 2;
  const point = (p: Point) => ({ x: insetX + (p.x - padding) * width / scale, y: insetY + (p.y - padding) * height / scale });
  const outline = new Path2D();
  for (const contour of outlines) {
    if (contour.length < 3) continue;
    const vertices = contour.map(point);
    const last = vertices[vertices.length - 1];
    outline.moveTo((last.x + vertices[0].x) / 2, (last.y + vertices[0].y) / 2);
    for (let i = 0; i < vertices.length; i++) {
      const p = vertices[i];
      const next = vertices[(i + 1) % vertices.length];
      outline.quadraticCurveTo(p.x, p.y, (p.x + next.x) / 2, (p.y + next.y) / 2);
    }
    outline.closePath();
  }
  const regions = data.sites.map(() => new Path2D());
  for (let y = 0; y < scale; y++) {
    let previous = -1;
    let start = 0;
    for (let x = 0; x <= scale; x++) {
      const site = x < scale ? siteForPoint((x + 0.5) / scale, (y + 0.5) / scale, data.sites) : -1;
      if (site !== previous) {
        if (previous >= 0) regions[previous].rect(insetX + start * width / scale, insetY + y * height / scale, (x - start) * width / scale, height / scale + 0.01);
        previous = site;
        start = x;
      }
    }
  }
  const result = { outline, regions };
  sizes.set(key, result);
  return result;
}