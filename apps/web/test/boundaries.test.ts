import { expect, test } from "bun:test";
import { encodeGraph, type GraphInput } from "../src/graph/encode.ts";
import { FLAG_LINEAR_MOTOR, FLAG_SIDING, parseGraph } from "../src/graph/format.ts";
import { boundaryCuts, boundaryReasons } from "../src/networks/boundaries.ts";
import { DEFAULT_RULES, type Rules } from "../src/networks/rules.ts";
import { cutReasonLabel } from "../src/ui/labels.ts";

// 0 — 1: 1067 mm DC meets 1067 mm AC. 1 — 2: AC meets dual gauge AC.
// 2 — 3: dual gauge meets 1435 mm. 0 — 4: a linear-motor siding.
const input: GraphInput = {
  gauges: ["1067", "1435"],
  powers: ["dc:1500:contact_line", "ac:20000:50:contact_line", "ac:25000:50:contact_line"],
  kinds: ["rail"],
  blocks: [
    { gauges: ["1067"], powers: ["dc:1500:contact_line"], lengthM: 1, kind: "rail" },
    { gauges: ["1067"], powers: ["ac:20000:50:contact_line"], lengthM: 1, kind: "rail" },
    { gauges: ["1067", "1435"], powers: ["ac:20000:50:contact_line"], lengthM: 1, kind: "rail" },
    { gauges: ["1435"], powers: ["ac:25000:50:contact_line"], lengthM: 1, kind: "rail" },
    {
      gauges: ["1067"],
      powers: ["dc:1500:contact_line"],
      lengthM: 1,
      kind: "rail",
      flags: FLAG_LINEAR_MOTOR | FLAG_SIDING,
    },
  ],
  links: [
    [0, 1],
    [1, 2],
    [2, 3],
    [0, 4],
  ],
};
const { meta, bin } = encodeGraph(input);
const graph = parseGraph(meta, bin);
const cuts = (rules: Partial<Rules>) => [...boundaryCuts(graph, { ...DEFAULT_RULES, ...rules })];
const labels = (rules: Partial<Rules>, link: number) =>
  boundaryReasons(graph, { ...DEFAULT_RULES, ...rules }, link).map((reason) =>
    cutReasonLabel(meta, reason),
  );

test("per mode: any change of gauges is a boundary", () => {
  expect(cuts({})).toEqual([0, 1, 1, 0]);
  expect(labels({}, 1)).toEqual(["軌間が違う（1067 mm と 1067 mm・1435 mm）"]);
});

test("dual mode: only links with no gauge in common", () => {
  expect(cuts({ gaugeMode: "dual" })).toEqual([0, 0, 0, 0]);
  expect(cuts({ gaugeMode: "any" })).toEqual([0, 0, 0, 0]);
});

test("power modes", () => {
  expect(cuts({ gaugeMode: "any", powerMode: "current" })).toEqual([1, 0, 0, 0]);
  expect(cuts({ gaugeMode: "any", powerMode: "system" })).toEqual([1, 0, 1, 0]);
  expect(labels({ gaugeMode: "any", powerMode: "current" }, 0)).toEqual([
    "電化が違う（直流 1500 V・架線 と 交流 20 kV 50 Hz・架線）",
  ]);
  // Two reasons at one link.
  expect(labels({ powerMode: "system" }, 2)).toEqual([
    "軌間が違う（1067 mm・1435 mm と 1435 mm）",
    "電化が違う（交流 20 kV 50 Hz・架線 と 交流 25 kV 50 Hz・架線）",
  ]);
});

test("linear motor, and disabled blocks are no boundary", () => {
  expect(cuts({ splitLinear: true })).toEqual([0, 1, 1, 1]);
  expect(labels({ splitLinear: true }, 3)).toEqual(["リニアモーターの線と普通の線の境目"]);
  expect(cuts({ splitLinear: true, includeSidings: false })).toEqual([0, 1, 1, 0]);
});
