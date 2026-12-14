import { describe, expect, it } from "vitest";
import { abilityClass } from "./abilities";
import { abilityColors, abilityIcon, abilityIconKind, abilityMention, abilityPaths, agentBadge, agentRole, appLogo, pictureIcon, readIconKind } from "./icons";

describe("picture marks", () => {
  it("draws distinct read marks with their specified colors", () => {
    for (const [kind, color] of [["weak", "#F4F4F6"], ["route", "#7CC8FF"], ["scope", "#FFB547"]] as const) {
      expect(abilityColors[kind]).toBe(color);
      expect(pictureIcon(kind, 18)).toContain(abilityPaths[kind]);
      expect(pictureIcon(kind, 18)).toContain(`color:${color}`);
      expect(pictureIcon(kind, 18)).toContain('width="18"');
    }
    expect(new Set([abilityPaths.weak, abilityPaths.route, abilityPaths.scope]).size).toBe(3);
    expect(readIconKind({ feature: "f" })).toBe("weak");
    expect(readIconKind({ feature: "a40", kind: "attack_plan" })).toBe("route");
    expect(readIconKind({ feature: "operator" })).toBe("scope");
    expect(readIconKind({ feature: "operator", ability: "Operator" })).toBe("scope");
    expect(readIconKind({ feature: "c", ability: "turret" })).toBe("turret");
    expect(readIconKind({ feature: "c" })).toBe("unknown");
  });
  it("recognizes named abilities in habit text without matching partial words", () => {
    expect(abilityMention("Holds Recon Bolt near A")).toBe("recon-bolt");
    expect(abilityMention("TRAPWIRE at B")).toBe("trapwire");
    expect(abilityMention("A Main")).toBeUndefined();
    expect(abilityMention("healthy position")).toBeUndefined();
  });
  it("maps the public abilities and normalizes case and spacing", () => {
    const abilities = ["alarmbot", "arc-rose", "gravnet", "haunt", "nanoswarm", "owl-drone", "prowler", "razorvine", "recon-bolt", "shear", "sonic-sensor", "spycam", "stealth-drone", "trademark", "trapwire", "turret", "zero-point"];
    for (const ability of abilities) {
      expect(abilityIconKind(ability)).not.toBe("unknown");
      expect(abilityIconKind(ability.toUpperCase().replaceAll("-", " "))).toBe(abilityIconKind(ability));
      expect(abilityIcon(ability, 18)).toContain(abilityPaths[abilityIconKind(ability)]);
    }
    expect(abilityIconKind("not an ability")).toBe("unknown");
    expect(abilityClass("recon-bolt")).toBe("recon");
    expect(abilityClass("alarmbot")).toBe("trap");
    expect(abilityClass("zero-point")).toBe("suppress");
    expect(abilityClass("shear")).toBe("other");
  });

  it("assigns each agent its role and unique monogram", () => {
    const groups = {
      Duelist: "jett neon phoenix raze reyna yoru iso waylay",
      Initiator: "breach fade gekko kay/o skye sova tejo",
      Controller: "astra brimstone clove harbor omen viper",
      Sentinel: "chamber cypher deadlock killjoy sage vyse veto",
    };
    const monograms = new Set<string>();
    for (const [role, names] of Object.entries(groups)) for (const name of names.split(" ")) {
      expect(agentRole(name.toUpperCase())).toBe(role);
      const badge = agentBadge(name);
      expect(badge).toContain('aria-hidden="true"');
      const monogram = badge.match(/data-monogram="([^"]+)"/)?.[1];
      expect(monogram).toMatch(/^[A-Z]{2}$/);
      monograms.add(monogram!);
    }
    expect(monograms.size).toBe(28);
    expect(agentRole("unknown")).toBe("Unknown");
    expect(agentBadge("unknown")).toContain('data-monogram="UN"');
    expect(agentBadge("KAY/O")).toContain('data-monogram="KO"');
  });

  it("draws the logo without text", () => {
    expect(appLogo(32)).toContain('class="app-logo"');
    expect(appLogo(32)).toContain('width="32"');
    expect(appLogo()).not.toMatch(/<text\b/i);
  });
});