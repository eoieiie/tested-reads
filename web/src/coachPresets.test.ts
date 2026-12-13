import { describe, expect, it } from "vitest";
import { COACH_PRESETS } from "./coachPresets";

describe("coach example profiles", () => {
  it("includes the requested utility-first ratings", () => {
    const utility = COACH_PRESETS.find((preset) => preset.name === "Utility-first")!;
    expect(utility.profile.events.filter((event) => event.facets.ability_class === "recon" && event.verdict === "useful"))
      .toHaveLength(3);
    expect(utility.profile.events.filter((event) => event.facets.ability_class === "trap" && event.verdict === "useful"))
      .toHaveLength(1);
    expect(utility.profile.prep_first).toBeNull();
  });

  it("includes the requested habit-first ratings and prep preference", () => {
    const habit = COACH_PRESETS.find((preset) => preset.name === "Habit-first")!;
    expect(habit.profile.prep_first).toBe("habits");
    expect(habit.profile.events.filter((event) => event.facets.kind === "weak_spot" && event.verdict === "useful"))
      .toHaveLength(2);
    expect(habit.profile.events.filter((event) => event.facets.ability_class === "recon" && event.verdict === "not_useful"))
      .toHaveLength(1);
  });

  it("models contrasting information and trap preferences with timing", () => {
    for (const [name, usefulClass, rejectedClass, window] of [
      ["Info-first", "recon", "trap", "0-20"],
      ["Trap-first", "trap", "recon", "20-40"],
    ]) {
      const profile = COACH_PRESETS.find((preset) => preset.name === name)!.profile;
      expect(profile.events.some((event) => event.facets.ability_class === usefulClass && event.verdict === "useful")).toBe(true);
      expect(profile.events.some((event) => event.facets.ability_class === rejectedClass && event.verdict === "not_useful")).toBe(true);
      expect(profile.events.some((event) => event.facets.window === window && event.verdict === "useful")).toBe(true);
    }
  });
});