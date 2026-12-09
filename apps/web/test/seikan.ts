// The Seikan example from docs/connectivity.md, shared by the tests.

import { FLAG_FREIGHT_ONLY } from "../src/graph/format.ts";
import type { GraphInput } from "../src/graph/encode.ts";

export const SEIKAN_BLOCK = {
  shinkansenHonshu: 0,
  shinkansenHokkaido: 1,
  dualGauge: 2,
  conventionalHonshu: 3,
  freight: 4,
  conventionalHokkaido: 5,
} as const;

export const seikan: GraphInput = {
  gauges: ["1067", "1435"],
  kinds: ["rail"],
  blocks: [
    { gauges: ["1435"], name: "北海道新幹線", lengthM: 30_000, kind: "rail" },
    { gauges: ["1435"], name: "北海道新幹線", lengthM: 40_000, kind: "rail" },
    { gauges: ["1067", "1435"], name: "海峡線", lengthM: 82_000, kind: "rail" },
    { gauges: ["1067"], name: "津軽線", lengthM: 30_000, kind: "rail" },
    { gauges: ["1067"], name: "海峡線", lengthM: 2_000, kind: "rail", flags: FLAG_FREIGHT_ONLY },
    { gauges: ["1067"], name: "道南いさりび鉄道線", lengthM: 38_000, kind: "rail" },
  ],
  links: [
    [0, 2],
    [2, 1],
    [3, 4],
    [4, 2],
    [2, 5],
  ],
};
