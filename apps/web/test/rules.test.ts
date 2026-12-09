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
    includeTowOnly: true,
    includeTram: true,
    includeIsolated: false,
  });
});

test("the URL hash form round-trips", () => {
  expect(encodeRulesHash(DEFAULT_RULES)).toBe("per-011110");
  const rules = {
    ...DEFAULT_RULES,
    gaugeMode: "dual" as const,
    includeSuspended: true,
    includeTram: false,
    includeIsolated: true,
  };
  expect(decodeRulesHash(encodeRulesHash(rules))).toEqual(rules);
  expect(decodeRulesHash("per-0111")).toBeUndefined();
  expect(decodeRulesHash("per-0111101")).toBeUndefined();
  expect(decodeRulesHash("all-01111")).toBeUndefined();
});

test("a hash from before the isolated switch keeps its default", () => {
  expect(decodeRulesHash("per-11111")).toEqual({ ...DEFAULT_RULES, includeSuspended: true });
});

test("stored rules fall back to defaults field by field", () => {
  expect(normalizeRules(null)).toEqual(DEFAULT_RULES);
  expect(normalizeRules({ gaugeMode: "x", includeFreight: false, includeTram: "no" })).toEqual({
    ...DEFAULT_RULES,
    includeFreight: false,
  });
});
