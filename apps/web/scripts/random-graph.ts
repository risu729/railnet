// A deterministic random graph about the size of Japan's, for the benchmarks
// (scripts/bench.ts, scripts/bench-browser.ts). It is synthetic, not OSM data.

import type { BlockInput, GraphInput } from "../src/graph/encode.ts";

const GAUGES = ["1067", "1435", "1372", "762", "monorail", "agt", "funicular", "unknown"];
const KINDS = ["rail", "narrow_gauge", "subway", "light_rail", "tram", "monorail", "funicular"];

export function randomGraph(nblocks: number, nlinks: number): GraphInput {
  // xorshift, so that runs compare.
  let seed = 0x5e_4f_0d_01;
  const random = (): number => {
    seed ^= seed << 13;
    seed ^= seed >>> 17;
    seed ^= seed << 5;
    return (seed >>> 0) / 0x1_00_00_00_00;
  };
  // Blocks on a grid 0.05 degrees apart (about 5 km), row by row, so that the mostly
  // local links join nearby blocks and each block has a few dozen within 10 km.
  const columns = Math.ceil(Math.sqrt(nblocks));
  const bbox = (b: number): [number, number, number, number] => {
    const lon = 125 + (b % columns) * 0.05;
    const lat = 20 + Math.floor(b / columns) * 0.05;
    return [lon, lat, lon + 0.02, lat + 0.02];
  };
  const blocks: BlockInput[] = Array.from({ length: nblocks }, (_, b) => {
    const r = random();
    const gauge =
      r < 0.7 ? "1067" : r < 0.85 ? "1435" : GAUGES[Math.floor(random() * GAUGES.length)]!;
    return {
      gauges: random() < 0.01 ? ["1067", "1435"] : [gauge],
      name: random() < 0.6 ? `line ${b % 2000}` : undefined,
      lengthM: 10 + random() * 3000,
      kind: random() < 0.03 ? "tram" : KINDS[Math.floor(random() * 4)]!,
      status: random() < 0.02 ? 1 : 0,
      flags: random() < 0.25 ? 1 << Math.floor(random() * 3) : 0,
      bbox: bbox(b),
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
  return { gauges: GAUGES, kinds: KINDS, blocks, links };
}
