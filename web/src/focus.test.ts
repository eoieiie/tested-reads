import { describe, expect, it } from "vitest";
import { controlSelector } from "./focus";

describe("controlSelector", () => {
  it("names a control by its data attributes and name only", () => {
    expect(controlSelector("BUTTON", [["class", "side-nav-item active"], ["data-action", "view"], ["data-view", "pool"], ["aria-current", "page"]]))
      .toBe('button[data-action="view"][data-view="pool"]');
    expect(controlSelector("SELECT", [["name", "team"], ["aria-label", "Team"]])).toBe('select[name="team"]');
  });

  it("escapes quotes, backslashes and line breaks in card keys", () => {
    expect(controlSelector("BUTTON", [["data-card-key", 'fake|"A"\\B']])).toBe('button[data-card-key="fake|\\"A\\"\\\\B"]');
    expect(controlSelector("BUTTON", [["data-item", "a\nb"]])).toBe('button[data-item="a\\a b"]');
  });

  it("returns null when nothing survives a redraw", () => {
    expect(controlSelector("A", [["href", "#"], ["class", "x"]])).toBeNull();
  });
});
