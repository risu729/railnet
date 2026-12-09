// Viewer-controlled connectivity rules (docs/connectivity.md, "Rules").

export type GaugeMode = "per" | "dual" | "any";

export interface Rules {
  gaugeMode: GaugeMode;
  includeSuspended: boolean;
  includeFreight: boolean;
  includeSidings: boolean;
  includeTowOnly: boolean;
  includeTram: boolean;
  includeIsolated: boolean;
}

export type IncludeRule = Exclude<keyof Rules, "gaugeMode">;

/** The owner-approved defaults (docs/README.md, 2026-12-09). */
export const DEFAULT_RULES: Readonly<Rules> = {
  gaugeMode: "per",
  includeSuspended: false,
  includeFreight: true,
  includeSidings: true,
  includeTowOnly: true,
  includeTram: true,
  includeIsolated: false,
};

export const GAUGE_MODES: readonly GaugeMode[] = ["per", "dual", "any"];

/** Order of the include switches in the UI and in the URL hash. */
export const INCLUDE_RULES: readonly IncludeRule[] = [
  "includeSuspended",
  "includeFreight",
  "includeSidings",
  "includeTowOnly",
  "includeTram",
  "includeIsolated",
];

const isGaugeMode = (value: unknown): value is GaugeMode =>
  typeof value === "string" && (GAUGE_MODES as readonly string[]).includes(value);

/** Fills in defaults for anything missing or malformed, for example stored JSON. */
export function normalizeRules(value: unknown): Rules {
  const rules: Rules = { ...DEFAULT_RULES };
  if (typeof value !== "object" || value === null) return rules;
  const record = value as Record<string, unknown>;
  if (isGaugeMode(record["gaugeMode"])) rules.gaugeMode = record["gaugeMode"];
  for (const key of INCLUDE_RULES) {
    const flag = record[key];
    if (typeof flag === "boolean") rules[key] = flag;
  }
  return rules;
}

/**
 * Compact form for the URL hash: `per-011110` (gauge mode, then the switches). A hash
 * from before `includeIsolated` existed has five switches and keeps its default.
 */
export function encodeRulesHash(rules: Rules): string {
  return `${rules.gaugeMode}-${INCLUDE_RULES.map((key) => (rules[key] ? "1" : "0")).join("")}`;
}

export function decodeRulesHash(text: string): Rules | undefined {
  const match = /^(per|dual|any)-([01]{5,6})$/.exec(text);
  if (!match) return undefined;
  const rules: Rules = { ...DEFAULT_RULES, gaugeMode: match[1] as GaugeMode };
  INCLUDE_RULES.forEach((key, i) => {
    const digit = match[2]![i];
    if (digit !== undefined) rules[key] = digit === "1";
  });
  return rules;
}
