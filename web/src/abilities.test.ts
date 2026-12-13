import { describe, expect, it } from "vitest";
import { abilityClass } from "./abilities";

describe("public ability classes", () => {
  it("classifies recon, trap, and suppress abilities", () => {
    for (const ability of ["recon-bolt", "owl-drone", "haunt", "prowler", "stealth-drone", "spycam"]) {
      expect(abilityClass(ability)).toBe("recon");
    }
    for (const ability of ["alarmbot", "trapwire", "nanoswarm", "razorvine", "gravnet"]) {
      expect(abilityClass(ability)).toBe("trap");
    }
    expect(abilityClass("turret")).toBe("trap");
    expect(abilityClass("zero-point")).toBe("suppress");
    expect(abilityClass("arc-rose")).toBe("suppress");
  });

  it("returns other for unknown or absent abilities", () => {
    expect(abilityClass("unknown-ability")).toBe("other");
    expect(abilityClass(undefined)).toBe("other");
  });
});