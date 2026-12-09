// Micro-benchmark of the network computation on a random graph about the size of
// Japan's (not part of CI): `mise run //apps/web:bench [-- blocks links]`.

import { encodeGraph } from "../src/graph/encode.ts";
import { parseGraph } from "../src/graph/format.ts";
import { computeNetworks } from "../src/networks/compute.ts";
import { DEFAULT_RULES, type Rules } from "../src/networks/rules.ts";
import { randomGraph } from "./random-graph.ts";

const nblocks = Number(process.argv[2] ?? 200_000);
const nlinks = Number(process.argv[3] ?? 300_000);
const runs = 7;

const input = randomGraph(nblocks, nlinks);

let started = performance.now();
const { meta, bin } = encodeGraph(input);
const encodeMs = performance.now() - started;
started = performance.now();
const graph = parseGraph(meta, bin);
const parseMs = performance.now() - started;

const median = (values: number[]): number =>
  values.toSorted((x, y) => x - y)[Math.floor(values.length / 2)]!;

console.log(
  `graph: ${nblocks} blocks, ${nlinks} links, ${(bin.byteLength / 1e6).toFixed(1)} MB graph.bin`,
);
console.log(
  `encode ${encodeMs.toFixed(0)} ms (benchmark setup), parse+validate ${parseMs.toFixed(1)} ms`,
);
const cases: [string, Partial<Rules>][] = [
  ["per (defaults)", {}],
  ["per, everything included", { includeSuspended: true }],
  ["per, freight and sidings excluded", { includeFreight: false, includeSidings: false }],
  ["dual", { gaugeMode: "dual" }],
  ["any", { gaugeMode: "any" }],
];
// Warm up the JIT so that the first case is not penalised.
for (let i = 0; i < 3; i++) computeNetworks(graph, DEFAULT_RULES);
for (const [label, rules] of cases) {
  const times: number[] = [];
  let networks = 0;
  for (let i = 0; i < runs; i++) {
    started = performance.now();
    networks = computeNetworks(graph, { ...DEFAULT_RULES, ...rules }).count;
    times.push(performance.now() - started);
  }
  console.log(
    `${label.padEnd(36)} median ${median(times).toFixed(1)} ms ` +
      `(min ${Math.min(...times).toFixed(1)}, max ${Math.max(...times).toFixed(1)}), ${networks} networks`,
  );
}
