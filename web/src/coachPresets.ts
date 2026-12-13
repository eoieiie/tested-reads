import type { CoachEvent, CoachProfile } from "./coach";

function rating(key: string, verdict: CoachEvent["verdict"], facets: CoachEvent["facets"], t: number): CoachEvent {
  return { key: `preset:${key}`, verdict, facets, t };
}

const utilityRecon = { kind: "utility", ability_class: "recon", scope: "on_map" } as const;
const utilityTrap = { kind: "utility", ability_class: "trap", scope: "on_map" } as const;
const weakSpot = { kind: "weak_spot", ability_class: "other", scope: "on_map" } as const;

export const COACH_PRESETS: { name: string; profile: CoachProfile }[] = [
  {
    name: "Utility-first",
    profile: {
      version: 1,
      prep_first: null,
      events: [
        rating("utility-recon-1", "useful", utilityRecon, 1),
        rating("utility-recon-2", "useful", utilityRecon, 2),
        rating("utility-recon-3", "useful", utilityRecon, 3),
        rating("utility-trap-1", "useful", utilityTrap, 4),
      ],
      pins: [],
      notes: {},
      goals: [],
    },
  },
  {
    name: "Habit-first",
    profile: {
      version: 1,
      prep_first: "habits",
      events: [
        rating("habit-weak-spot-1", "useful", weakSpot, 1),
        rating("habit-weak-spot-2", "useful", weakSpot, 2),
        rating("habit-recon-1", "not_useful", utilityRecon, 3),
      ],
      pins: [],
      notes: {},
      goals: [],
    },
  },
  {
    name: "Info-first",
    profile: {
      version: 1,
      prep_first: null,
      events: [
        rating("info-recon-early-1", "useful", { ...utilityRecon, window: "0-20" }, 1),
        rating("info-recon-early-2", "useful", { ...utilityRecon, window: "0-20" }, 2),
        rating("info-recon-3", "useful", utilityRecon, 3),
        rating("info-trap-1", "not_useful", utilityTrap, 4),
        rating("info-trap-2", "not_useful", utilityTrap, 5),
      ],
      pins: [],
      notes: {},
      goals: [],
    },
  },
  {
    name: "Trap-first",
    profile: {
      version: 1,
      prep_first: null,
      events: [
        rating("trap-late-1", "useful", { ...utilityTrap, window: "20-40" }, 1),
        rating("trap-late-2", "useful", { ...utilityTrap, window: "20-40" }, 2),
        rating("trap-3", "useful", utilityTrap, 3),
        rating("trap-recon-1", "not_useful", utilityRecon, 4),
        rating("trap-recon-2", "not_useful", utilityRecon, 5),
      ],
      pins: [],
      notes: {},
      goals: [],
    },
  },
];