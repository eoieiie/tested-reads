import { describe, expect, it } from "vitest";
import {
  escapeHtml,
  featureLabel,
  formatHeldMatch,
  formatKn,
  formatPercent,
  formatPp,
  formatTime,
  isBelowRoundThreshold,
} from "./format";

describe("display formatting", () => {
  it("formats k/n counts", () => {
    expect(formatKn(7, 12)).toBe("7/12");
  });

  it("labels an unavailable held-out match as only one match", () => {
    expect(formatHeldMatch(0, 0)).toBe("Only one match");
    expect(formatHeldMatch(2, 5)).toBe("Held in latest match 2/5");
  });

  it("formats rates and unavailable values", () => {
    expect(formatPercent(0.625)).toBe("63%");
    expect(formatPercent(0.625, 1)).toBe("62.5%");
    expect(formatPercent(null)).toBe("—");
  });

  it("formats signed percentage-point deltas", () => {
    expect(formatPp(2.35)).toBe("+2.4 pp");
    expect(formatPp(-1.25)).toBe("-1.3 pp");
    expect(formatPp(0)).toBe("0.0 pp");
    expect(formatPp(undefined)).toBe("—");
  });

  it("formats seconds as m:ss", () => {
    expect(formatTime(0)).toBe("0:00");
    expect(formatTime(65)).toBe("1:05");
    expect(formatTime(-3)).toBe("0:00");
  });

  it("labels recommendation features and readable unknown IDs", () => {
    expect(featureLabel("a")).toBe("Attack plan");
    expect(featureLabel("c")).toBe("Utility to clear");
    expect(featureLabel("f")).toBe("Weak spot");
    expect(featureLabel("new_feature-id")).toBe("New Feature Id");
  });

  it("uses the eight-round grey threshold", () => {
    expect(isBelowRoundThreshold(7)).toBe(true);
    expect(isBelowRoundThreshold(8)).toBe(false);
  });

  it("escapes text before inserting it into HTML", () => {
    expect(escapeHtml(`<A title="x">O'Neil & Co</A>`)).toBe("&lt;A title=&quot;x&quot;&gt;O&#39;Neil &amp; Co&lt;/A&gt;");
  });
});