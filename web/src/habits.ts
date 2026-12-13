import type { RosterHabit } from "./data";

type SeriesEntry = RosterHabit["series"][number];
type EventEntry = RosterHabit["by_event"][number];
type Counts = { k: number; n: number; rate: number | null };

/** Aggregate series entries through the selected calendar date. */
export function recomputeUntil(series: SeriesEntry[], date: string): Counts {
  const counts = series.reduce((sum, entry) => {
    if (entry.date.slice(0, 10) <= date) {
      sum.k += entry.k;
      sum.n += entry.n;
    }
    return sum;
  }, { k: 0, n: 0 });
  return { ...counts, rate: counts.n ? counts.k / counts.n : null };
}

/** Compare series before and from a goal date, optionally limiting the history. */
export function splitAtGoal(series: SeriesEntry[], goalDate: string, throughDate = "\uffff"): { before: Counts; after: Counts } {
  const visible = series.filter((entry) => entry.date.slice(0, 10) <= throughDate);
  return {
    before: recomputeUntil(visible.filter((entry) => entry.date.slice(0, 10) < goalDate), throughDate),
    after: recomputeUntil(visible.filter((entry) => entry.date.slice(0, 10) >= goalDate), throughDate),
  };
}

/** Order event aggregates by their earliest dated series entry, with undated events last. */
export function sortEventsByDate(events: EventEntry[], series: SeriesEntry[]): EventEntry[] {
  const dates = new Map<string, string>();
  for (const entry of series) {
    if (!entry.date) continue;
    const previous = dates.get(entry.event);
    if (!previous || entry.date < previous) dates.set(entry.event, entry.date);
  }
  return [...events].sort((a, b) => (dates.get(a.event) ?? "\uffff").localeCompare(dates.get(b.event) ?? "\uffff"));
}