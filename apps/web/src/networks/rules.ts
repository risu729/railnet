// Viewer-controlled connectivity rules (docs/connectivity.md, "Rules").

export type GaugeMode = "per" | "dual" | "any";
export type PowerMode = "any" | "current" | "system";

export interface Rules {
  gaugeMode: GaugeMode;
  includeSuspended: boolean;
  includeFreight: boolean;
  includeSidings: boolean;
  includeTram: boolean;
  includeIsolated: boolean;
  powerMode: PowerMode;
  splitLinear: boolean;
}

export type IncludeRule =
  | "includeSuspended"
  | "includeFreight"
  | "includeSidings"
  | "includeTram"
  | "includeIsolated";

/** The owner-approved defaults (docs/README.md, 2026-12-09 and 2026-12-09 18:55 UTC). */
export const DEFAULT_RULES: Readonly<Rules> = {
  gaugeMode: "per",
  includeSuspended: false,
  includeFreight: true,
  includeSidings: true,
  includeTram: true,
  includeIsolated: false,
  powerMode: "any",
  splitLinear: false,
};

export const GAUGE_MODES: readonly GaugeMode[] = ["per", "dual", "any"];
export const POWER_MODES: readonly PowerMode[] = ["any", "current", "system"];

/** Order of the include switches in the UI and in the URL hash. */
export const INCLUDE_RULES: readonly IncludeRule[] = [
  "includeSuspended",
  "includeFreight",
  "includeSidings",
  "includeTram",
  "includeIsolated",
];

const isGaugeMode = (value: unknown): value is GaugeMode =>
  typeof value === "string" && (GAUGE_MODES as readonly string[]).includes(value);

const isPowerMode = (value: unknown): value is PowerMode =>
  typeof value === "string" && (POWER_MODES as readonly string[]).includes(value);

/** Fills in defaults for anything missing or malformed, for example stored JSON. */
export function normalizeRules(value: unknown): Rules {
  const rules: Rules = { ...DEFAULT_RULES };
  if (typeof value !== "object" || value === null) return rules;
  const record = value as Record<string, unknown>;
  if (isGaugeMode(record["gaugeMode"])) rules.gaugeMode = record["gaugeMode"];
  if (isPowerMode(record["powerMode"])) rules.powerMode = record["powerMode"];
  for (const key of [...INCLUDE_RULES, "splitLinear"] as const) {
    const flag = record[key];
    if (typeof flag === "boolean") rules[key] = flag;
  }
  return rules;
}

const bit = (value: boolean): string => (value ? "1" : "0");

/**
 * Compact form for the URL hash: `per-01110-any-0` (gauge mode, the include switches,
 * power mode, split linear-motor track). A hash with four include switches, from
 * before `includeIsolated` existed, keeps that switch at its default.
 */
export function encodeRulesHash(rules: Rules): string {
  const includes = INCLUDE_RULES.map((key) => bit(rules[key])).join("");
  return `${rules.gaugeMode}-${includes}-${rules.powerMode}-${bit(rules.splitLinear)}`;
}

export function decodeRulesHash(text: string): Rules | undefined {
  const match = /^(per|dual|any)-([01]{4,5})-(any|current|system)-([01])$/.exec(text);
  if (match) {
    const rules: Rules = {
      ...DEFAULT_RULES,
      gaugeMode: match[1] as GaugeMode,
      powerMode: match[3] as PowerMode,
      splitLinear: match[4] === "1",
    };
    INCLUDE_RULES.forEach((key, i) => {
      const digit = match[2]![i];
      if (digit !== undefined) rules[key] = digit === "1";
    });
    return rules;
  }
  // Links shared before 2026-12-10 (`per-01111`): suspended, freight, sidings, the
  // removed tow-only switch, tram. Leaving out tow-only track split 大江戸線 from 浅草線,
  // which splitLinear now does.
  const old = /^(per|dual|any)-([01])([01])([01])([01])([01])$/.exec(text);
  if (!old) return undefined;
  return {
    ...DEFAULT_RULES,
    gaugeMode: old[1] as GaugeMode,
    includeSuspended: old[2] === "1",
    includeFreight: old[3] === "1",
    includeSidings: old[4] === "1",
    splitLinear: old[5] === "0",
    includeTram: old[6] === "1",
  };
}
