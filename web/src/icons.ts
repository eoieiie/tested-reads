import { escapeHtml } from "./format";
import type { RecommendationItem } from "./data";

export type AbilityIconKind = "scan" | "drone" | "camera" | "alarm" | "turret" | "tripwire" | "area" | "suppress" | "flash" | "wall" | "smoke" | "heal" | "weak" | "route" | "scope" | "unknown";

export const abilityPaths: Record<AbilityIconKind, string> = {
  scan: "M12 12a1 1 0 1 0 0.01 0 M8 8a6 6 0 0 0 0 8 M16 8a6 6 0 0 1 0 8 M5 5a10 10 0 0 0 0 14 M19 5a10 10 0 0 1 0 14",
  drone: "M8 11h8l1 4H7z M12 11V8 M3 8a3 3 0 1 0 6 0a3 3 0 1 0-6 0 M15 8a3 3 0 1 0 6 0a3 3 0 1 0-6 0 M9 18h6",
  camera: "M5 6h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2 M9 11.5a3 3 0 1 0 6 0a3 3 0 1 0-6 0 M12 17v3 M9 20h6",
  alarm: "M5 17h14l-2-3V10a5 5 0 0 0-10 0v4z M10 20h4 M12 3v2",
  turret: "M6 20l2-7h8l2 7z M9 13V9h6v4 M12 9V5h6",
  tripwire: "M4 5v14 M20 5v14 M4 12h3 M10 12h4 M17 12h3",
  area: "M12 3a9 9 0 0 1 5 1.5 M20 7a9 9 0 0 1 1 5 M20 17a9 9 0 0 1-4 3 M11 21a9 9 0 0 1-5-2 M3 15a9 9 0 0 1 0-5 M5 6a9 9 0 0 1 3-2 M9 10h.01 M15 10h.01 M12 15h.01",
  suppress: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18 M6 18L18 6",
  flash: "M12 3l2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z",
  wall: "M4 5h16v5H4z M4 10h16v5H4z M4 15h16v5H4z M10 5v5 M15 10v5 M10 15v5",
  smoke: "M7 19h11a4 4 0 0 0 0-8h-.5A6 6 0 0 0 6 10a4.5 4.5 0 0 0 1 9z",
  heal: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18 M12 8v8 M8 12h8",
  weak: "M12 3l8 3v5c0 5-3.5 8-8 10-4.5-2-8-5-8-10V6l5-2 2 3 2-3z",
  route: "M4 19v-5a7 7 0 0 1 7-7h8 M15 3l4 4-4 4",
  scope: "M12 5a7 7 0 1 0 0 14a7 7 0 1 0 0-14 M12 2v5 M12 17v5 M2 12h5 M17 12h5",
  unknown: "M12 7l5 5-5 5-5-5z",
};

const kinds: Record<string, AbilityIconKind> = {
  "recon-bolt": "scan", haunt: "scan", "sonic-sensor": "scan",
  "owl-drone": "drone", "stealth-drone": "drone", prowler: "drone", spycam: "camera",
  alarmbot: "alarm", turret: "turret", trapwire: "tripwire", trademark: "tripwire",
  nanoswarm: "area", razorvine: "area", gravnet: "area", "zero-point": "suppress",
  "arc-rose": "flash", shear: "wall", smoke: "smoke", heal: "heal",
};

export const abilityColors: Record<AbilityIconKind, string> = {
  scan: "#7CC8FF", drone: "#7CC8FF", camera: "#7CC8FF", alarm: "#FFB547", turret: "#FFB547", tripwire: "#FFB547", area: "#FFB547", suppress: "#C9A7FF", flash: "#C9A7FF", wall: "#9AA3AD", smoke: "#9AA3AD", heal: "#6EE7B7", weak: "#F4F4F6", route: "#7CC8FF", scope: "#FFB547", unknown: "#9AA3AD",
};

export function abilityIconKind(ability?: string): AbilityIconKind {
  return kinds[(ability ?? "").trim().toLowerCase().replace(/[\s-]+/g, "-")] ?? "unknown";
}

export function abilityMention(text: string): string | undefined {
  const normalized = text.toLowerCase().replace(/[\s-]+/g, "-");
  return Object.keys(kinds).find((name) => new RegExp(`(?:^|[^a-z0-9])${name}(?:$|[^a-z0-9])`).test(normalized));
}

export function abilityIcon(ability?: string, size = 24): string {
  return pictureIcon(abilityIconKind(ability), size);
}

/** Render an original picture mark for a read or ability. */
export function pictureIcon(kind: AbilityIconKind, size = 24): string {
  return `<svg class="ability-icon" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:${abilityColors[kind]}"><path d="${abilityPaths[kind]}"/></svg>`;
}

/** Select a read mark when no ability is available. */
export function readIconKind(item: Pick<RecommendationItem, "feature" | "kind" | "ability">): AbilityIconKind {
  if (item.feature === "operator") return "scope";
  if (item.ability) return abilityIconKind(item.ability);
  if (item.kind === "weak_spot" || item.feature === "f") return "weak";
  if (item.kind === "attack_plan" || item.feature === "a40") return "route";
  return "unknown";
}

export function appLogo(size = 28): string {
  return `<svg class="app-logo" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 32 32" fill="none"><rect width="32" height="32" rx="8" fill="#D4FF3F"/><path d="M23.5 14A9 9 0 1 1 19 9" stroke="#0B0B0D" stroke-width="2.5" stroke-linecap="round"/><path d="M11 16l4 4L27 6" stroke="#0B0B0D" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}

type AgentRole = "Duelist" | "Initiator" | "Controller" | "Sentinel" | "Unknown";
const agents: Record<string, [AgentRole, string]> = {
  astra: ["Controller", "AS"], breach: ["Initiator", "BR"], brimstone: ["Controller", "BM"], chamber: ["Sentinel", "CH"], clove: ["Controller", "CL"], cypher: ["Sentinel", "CY"], deadlock: ["Sentinel", "DL"], fade: ["Initiator", "FA"], gekko: ["Initiator", "GK"], harbor: ["Controller", "HB"], iso: ["Duelist", "IS"], jett: ["Duelist", "JT"], "kay/o": ["Initiator", "KO"], killjoy: ["Sentinel", "KJ"], neon: ["Duelist", "NE"], omen: ["Controller", "OM"], phoenix: ["Duelist", "PX"], raze: ["Duelist", "RZ"], reyna: ["Duelist", "RN"], sage: ["Sentinel", "SG"], skye: ["Initiator", "SK"], sova: ["Initiator", "SV"], tejo: ["Initiator", "TJ"], veto: ["Sentinel", "VT"], viper: ["Controller", "VP"], vyse: ["Sentinel", "VY"], waylay: ["Duelist", "WL"], yoru: ["Duelist", "YR"],
};
const roleColors: Record<AgentRole, string> = { Duelist: "#FF7A66", Initiator: "#7CC8FF", Controller: "#C9A7FF", Sentinel: "#6EE7B7", Unknown: "#9AA3AD" };

export function agentRole(agent?: string): AgentRole {
  return agents[(agent ?? "").trim().toLowerCase()]?.[0] ?? "Unknown";
}

export function agentBadge(agent?: string): string {
  const name = (agent ?? "").trim();
  const monogram = agents[name.toLowerCase()]?.[1] ?? name.slice(0, 2).toUpperCase();
  const color = roleColors[agentRole(name)];
  return `<span class="agent-badge" aria-hidden="true" data-monogram="${escapeHtml(monogram)}" style="color:${color};background:${color}38"></span>`;
}