// Display choices: they change how the map draws the tracks, never a network. They are
// kept in localStorage but not in the URL hash, which holds only the rules.

export interface Display {
  /** Boundary markers (▲) where the rules cut a link. */
  showBoundaries: boolean;
  /** Track that no network takes under the rules, drawn light grey. */
  showDisabled: boolean;
  /** Line width as a multiple of the default widths (src/map/layers.ts). */
  lineWidth: number;
  /** Opacity of the other tracks while a network is selected. */
  dimmedOpacity: number;
}

export const DEFAULT_DISPLAY: Readonly<Display> = {
  showBoundaries: true,
  showDisabled: true,
  lineWidth: 1,
  dimmedOpacity: 0.2,
};

/** The range of each slider. */
export const LINE_WIDTH_RANGE = { min: 0.5, max: 3, step: 0.25 } as const;
export const DIMMED_OPACITY_RANGE = { min: 0, max: 0.6, step: 0.05 } as const;

type Range = { min: number; max: number; step: number };

const inRange = (value: unknown, range: Range): value is number =>
  typeof value === "number" && Number.isFinite(value) && value >= range.min && value <= range.max;

/** Fills in defaults for anything missing or malformed, for example stored JSON. */
export function normalizeDisplay(value: unknown): Display {
  const display: Display = { ...DEFAULT_DISPLAY };
  if (typeof value !== "object" || value === null) return display;
  const record = value as Record<string, unknown>;
  for (const key of ["showBoundaries", "showDisabled"] as const) {
    const flag = record[key];
    if (typeof flag === "boolean") display[key] = flag;
  }
  if (inRange(record["lineWidth"], LINE_WIDTH_RANGE)) display.lineWidth = record["lineWidth"];
  if (inRange(record["dimmedOpacity"], DIMMED_OPACITY_RANGE)) {
    display.dimmedOpacity = record["dimmedOpacity"];
  }
  return display;
}

export const isDefaultDisplay = (display: Display): boolean =>
  (Object.keys(DEFAULT_DISPLAY) as (keyof Display)[]).every(
    (key) => display[key] === DEFAULT_DISPLAY[key],
  );

const STORAGE_KEY = "railnet:display:v1";

export function initialDisplay(): Display {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return normalizeDisplay(stored === null ? null : JSON.parse(stored));
  } catch {
    return normalizeDisplay(null);
  }
}

export function storeDisplay(display: Display): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(display));
  } catch {
    // Storage can be unavailable; the choices then last until the page is closed.
  }
}
