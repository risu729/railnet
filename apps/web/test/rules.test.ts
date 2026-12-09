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
  });
});

test("the URL hash form round-trips", () => {
  expect(encodeRulesHash(DEFAULT_RULES)).toBe("per-01111");
  const rules = {
    ...DEFAULT_RULES,
    gaugeMode: "dual" as const,
    includeSuspended: true,
    includeTram: false,
  };
  expect(decodeRulesHash(encodeRulesHash(rules))).toEqual(rules);
  expect(decodeRulesHash("per-0111")).toBeUndefined();
  expect(decodeRulesHash("all-01111")).toBeUndefined();
});

test("stored rules fall back to defaults field by field", () => {
  expect(normalizeRules(null)).toEqual(DEFAULT_RULES);
  expect(normalizeRules({ gaugeMode: "x", includeFreight: false, includeTram: "no" })).toEqual({
    ...DEFAULT_RULES,
    includeFreight: false,
  });
});
