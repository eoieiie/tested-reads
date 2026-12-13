import { describe, expect, it } from "vitest";
import { recomputeUntil, sortEventsByDate, splitAtGoal } from "./habits";

const series = [
  { date: "2026-02-02T18:00:00Z", event: "Stage B", k: 3, n: 5 },
  { date: "2026-01-01T10:00:00Z", event: "Stage A", k: 2, n: 4 },
  { date: "2026-02-02T20:00:00Z", event: "Stage B", k: 1, n: 2 },
];

describe("habit history", () => {
  it("recomputes through the whole selected date and handles empty ranges", () => {
    expect(recomputeUntil(series, "2026-01-01")).toEqual({ k: 2, n: 4, rate: 0.5 });
    expect(recomputeUntil(series, "2026-02-02")).toEqual({ k: 6, n: 11, rate: 6 / 11 });
    expect(recomputeUntil(series, "2025-12-31")).toEqual({ k: 0, n: 0, rate: null });
  });

  it("splits before and from the goal date, optionally through a selected date", () => {
    expect(splitAtGoal(series, "2026-02-02")).toEqual({
      before: { k: 2, n: 4, rate: 0.5 }, after: { k: 4, n: 7, rate: 4 / 7 },
    });
    expect(splitAtGoal(series, "2026-02-02", "2026-01-01").after).toEqual({ k: 0, n: 0, rate: null });
    expect(splitAtGoal([], "2026-02-02").before).toEqual({ k: 0, n: 0, rate: null });
  });

  it("sorts events by their earliest series date without changing the input", () => {
    const events = [{ event: "Unknown", k: 0, n: 0 }, { event: "Stage B", k: 4, n: 7 }, { event: "Stage A", k: 2, n: 4 }];
    expect(sortEventsByDate(events, series).map((entry) => entry.event)).toEqual(["Stage A", "Stage B", "Unknown"]);
    expect(events[0].event).toBe("Unknown");
  });
});