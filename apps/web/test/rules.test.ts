import { expect, test } from "bun:test";
import {
  DEFAULT_RULES,
  decodeRulesHash,
  encodeRulesHash,
  normalizeRules,
} from "../src/networks/rules.ts";

test("defaults follow the approved design", () => {
  expect(DEFAULT_RULES).toEqual({
    gaugeMode: "per",
    includeSuspended: false,
    includeFreight: true,
    includeSidings: true,
    includeTram: true,
    includeIsolated: false,
    powerMode: "any",
    splitLinear: false,
  });
});

test("the URL hash form round-trips", () => {
  expect(encodeRulesHash(DEFAULT_RULES)).toBe("per-01110-any-0");
  const rules = {
    ...DEFAULT_RULES,
    gaugeMode: "dual" as const,
    includeSuspended: true,
    includeTram: false,
    includeIsolated: true,
    powerMode: "current" as const,
    splitLinear: true,
  };
  expect(decodeRulesHash(encodeRulesHash(rules))).toEqual(rules);
  expect(decodeRulesHash("per-0111")).toBeUndefined();
  expect(decodeRulesHash("per-0111-all-0")).toBeUndefined();
  expect(decodeRulesHash("per-011101-any-0")).toBeUndefined();
  // Four include switches: from before the isolated switch.
  expect(decodeRulesHash("per-1111-any-0")).toEqual({ ...DEFAULT_RULES, includeSuspended: true });
  expect(decodeRulesHash("all-01111")).toBeUndefined();
});

test("links shared before the tow-only switch was removed still open", () => {
  expect(decodeRulesHash("per-01111")).toEqual(DEFAULT_RULES);
  expect(decodeRulesHash("any-10100")).toEqual({
    ...DEFAULT_RULES,
    gaugeMode: "any",
    includeSuspended: true,
    includeFreight: false,
    includeSidings: true,
    includeTram: false,
    splitLinear: true,
  });
});

test("stored rules fall back to defaults field by field", () => {
  expect(normalizeRules(null)).toEqual(DEFAULT_RULES);
  expect(normalizeRules({ gaugeMode: "x", includeFreight: false, includeTram: "no" })).toEqual({
    ...DEFAULT_RULES,
    includeFreight: false,
  });
});
