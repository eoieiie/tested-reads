import { describe, expect, it } from "vitest";
import { abilityClass } from "./abilities";
import { abilityIcon, abilityIconKind, abilityMention, abilityPaths, agentBadge, agentRole, appLogo } from "./icons";

describe("picture marks", () => {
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