// Rule choices persist in localStorage, and the URL hash (`#rules=per-01110-any-0`) makes a
// view shareable. A hash wins over the stored choice.

import { decodeRulesHash, encodeRulesHash, normalizeRules, type Rules } from "../networks/rules.ts";

const STORAGE_KEY = "railnet:rules:v1";
const HASH_KEY = "rules";

/** The rules in the URL hash, if it holds valid ones. */
export const rulesFromHash = (): Rules | undefined =>
  decodeRulesHash(new URLSearchParams(location.hash.slice(1)).get(HASH_KEY) ?? "");

export function initialRules(): Rules {
  const fromHash = rulesFromHash();
  if (fromHash) return fromHash;
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return normalizeRules(stored === null ? null : JSON.parse(stored));
  } catch {
    return normalizeRules(null);
  }
}

export function storeRules(rules: Rules): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(rules));
  } catch {
    // Storage can be unavailable (private browsing, quota); the hash still works.
  }
  const params = new URLSearchParams(location.hash.slice(1));
  params.set(HASH_KEY, encodeRulesHash(rules));
  history.replaceState(null, "", `#${params.toString()}`);
}
