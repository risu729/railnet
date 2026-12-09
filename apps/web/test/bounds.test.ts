import { expect, test } from "bun:test";
import { encodeGraph } from "../src/graph/encode.ts";
import { parseGraph } from "../src/graph/format.ts";
import { networkBounds } from "../src/networks/bounds.ts";
import { computeNetworks } from "../src/networks/compute.ts";
import { DEFAULT_RULES } from "../src/networks/rules.ts";

// Blocks 0 and 1 form one network; block 2, far away and short, is a network of its own.
const { meta, bin } = encodeGraph({
  gauges: ["1067"],
  kinds: ["rail"],
  blocks: [
    { gauges: ["1067"], lengthM: 5000, kind: "rail", bbox: [139.7, 35.6, 139.8, 35.7] },
    { gauges: ["1067"], lengthM: 3000, kind: "rail", bbox: [139.75, 35.65, 139.9, 35.68] },
    { gauges: ["1067"], lengthM: 120, kind: "rail", bbox: [141.35, 43.06, 141.351, 43.061] },
  ],
  links: [[0, 1]],
});
const graph = parseGraph(meta, bin);
const result = computeNetworks(graph, DEFAULT_RULES);

test("a network's bounds cover all of its blocks", () => {
  const net = result.primary[0]!;
  const bounds = networkBounds(graph, result, net)!;
  expect(bounds.map((v) => Math.round(v * 1000) / 1000)).toEqual([139.7, 35.6, 139.9, 35.7]);
});

test("a short network has bounds although no tile is loaded", () => {
  const bounds = networkBounds(graph, result, result.primary[2]!)!;
  expect(bounds[0]).toBeCloseTo(141.35, 4);
  expect(bounds[3]).toBeCloseTo(43.061, 4);
});

test("a network with no block has no bounds", () => {
  expect(networkBounds(graph, result, result.count)).toBeNull();
});

test("parseGraph rejects a bounding box that is not a box", () => {
  const bad = encodeGraph({
    gauges: ["1067"],
    kinds: ["rail"],
    blocks: [{ gauges: ["1067"], lengthM: 1, kind: "rail", bbox: [140, 36, 139, 35] }],
    links: [],
  });
  expect(() => parseGraph(bad.meta, bad.bin)).toThrow(/bounding box/);
});
