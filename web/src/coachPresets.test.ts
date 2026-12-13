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
});