/** A control named by the attributes that survive a redraw, and which of its matches it was. */
export interface FocusMark { selector: string; index: number }

/** Returns a selector for a control from its tag, name and data attributes, or null when nothing names it. */
export function controlSelector(tag: string, attributes: readonly (readonly [string, string])[]): string | null {
  const named = attributes.filter(([key]) => key === "name" || key.startsWith("data-"));
  if (!named.length) return null;
  return tag.toLowerCase() + named.map(([key, value]) => `[${key}="${value.replace(/["\\]/g, "\\$&").replace(/\n/g, "\\a ")}"]`).join("");
}

/** Remembers the focused control inside `root`; null when focus is elsewhere. */
export function markFocus(root: HTMLElement): FocusMark | null {
  const active = root.ownerDocument.activeElement;
  if (!(active instanceof HTMLElement) || active === root || !root.contains(active)) return null;
  const selector = controlSelector(active.tagName, Array.from(active.attributes, (attribute) => [attribute.name, attribute.value] as const));
  return selector ? { selector, index: Array.from(root.querySelectorAll(selector)).indexOf(active) } : null;
}

/** Gives focus back to the remembered control without scrolling; false when it is gone. */
export function returnFocus(root: HTMLElement, mark: FocusMark): boolean {
  const matches = root.querySelectorAll<HTMLElement>(mark.selector);
  const control = matches[Math.min(mark.index, matches.length - 1)];
  control?.focus({ preventScroll: true });
  return Boolean(control);
}
