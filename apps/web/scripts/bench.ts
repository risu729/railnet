// Micro-benchmark of the network computation on a random graph about the size of
// Japan's (not part of CI): `mise run //apps/web:bench [-- blocks links]`.

import { encodeGraph, type BlockInput } from "../src/graph/encode.ts";
import { parseGraph } from "../src/graph/format.ts";
import { computeNetworks } from "../src/networks/compute.ts";
import { DEFAULT_RULES, type Rules } from "../src/networks/rules.ts";

const nblocks = Number(process.argv[2] ?? 200_000);
const nlinks = Number(process.argv[3] ?? 300_000);
const runs = 7;

// Deterministic xorshift so that runs compare.
let seed = 0x5e_4f_0d_01;
const random = (): number => {
  seed ^= seed << 13;
  seed ^= seed >>> 17;
  seed ^= seed << 5;
  return (seed >>> 0) / 0x1_00_00_00_00;
};

const gauges = ["1067", "1435", "1372", "762", "monorail", "agt", "unknown"];
const kinds = ["rail", "narrow_gauge", "subway", "light_rail", "tram", "monorail"];
const blocks: BlockInput[] = Array.from({ length: nblocks }, (_, b) => {
  const r = random();
  const gauge =
    r < 0.7 ? "1067" : r < 0.85 ? "1435" : gauges[Math.floor(random() * gauges.length)]!;
  return {
    gauges: random() < 0.01 ? ["1067", "1435"] : [gauge],
    name: random() < 0.6 ? `line ${b % 2000}` : undefined,
    lengthM: 10 + random() * 3000,
    kind: random() < 0.03 ? "tram" : kinds[Math.floor(random() * 4)]!,
    status: random() < 0.02 ? 1 : 0,
    flags: random() < 0.25 ? 1 << Math.floor(random() * 3) : 0,
  };
});
// Mostly local links (like track), plus some long-range ones.
const links: [number, number][] = [];
while (links.length < nlinks) {
  const a = Math.floor(random() * nblocks);
  const b =
    random() < 0.9
      ? Math.min(nblocks - 1, a + 1 + Math.floor(random() * 50))
      : Math.floor(random() * nblocks);
  if (a !== b) links.push([a, b]);
}

let started = performance.now();
const { meta, bin } = encodeGraph({ gauges, kinds, blocks, links });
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
