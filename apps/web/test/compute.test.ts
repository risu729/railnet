import { describe, expect, test } from "bun:test";
import { encodeGraph, type GraphInput } from "../src/graph/encode.ts";
import {
  FLAG_FREIGHT_ONLY,
  FLAG_ISOLATED,
  FLAG_LINEAR_MOTOR,
  FLAG_SIDING,
  STATUS_SUSPENDED,
  parseGraph,
} from "../src/graph/format.ts";
import { nearBlockPairs } from "../src/networks/colors.ts";
import { computeNetworks, popcount32, type NetworkResult } from "../src/networks/compute.ts";
import { DEFAULT_RULES, type Rules } from "../src/networks/rules.ts";
import { PALETTE_OKLAB, REFERENCE_COLORS, SMALL_NETWORK_M } from "../src/map/palette.ts";
import { SEIKAN_BLOCK as S, seikan } from "./seikan.ts";

const graphOf = (input: GraphInput) => {
  const { meta, bin } = encodeGraph(input);
  return parseGraph(meta, bin);
};

const run = (input: GraphInput, rules: Partial<Rules> = {}) =>
  computeNetworks(graphOf(input), { ...DEFAULT_RULES, ...rules });

/** Three linked 1067 mm blocks A-B-C, with `attributes` applied to the middle one. */
const chain = (attributes: Partial<GraphInput["blocks"][number]>): GraphInput => ({
  gauges: ["1067", "1372"],
  kinds: ["rail", "tram"],
  blocks: [
    { gauges: ["1067"], name: "A", lengthM: 100, kind: "rail" },
    { gauges: ["1067"], name: "B", lengthM: 10, kind: "rail", ...attributes },
    { gauges: ["1067"], name: "C", lengthM: 100, kind: "rail" },
  ],
  links: [
    [0, 1],
    [1, 2],
  ],
});

const colorOf = (result: NetworkResult, block: number) => result.color[result.primary[block]!]!;

/** A box 0.01 degrees wide whose west edge is at `lon`. */
const at = (lon: number): [number, number, number, number] => [lon, 35.7, lon + 0.01, 35.8];

const oklabDistance = (a: number, b: number): number => {
  const [l1, a1, b1] = PALETTE_OKLAB[a]!;
  const [l2, a2, b2] = PALETTE_OKLAB[b]!;
  return Math.hypot(l1 - l2, a1 - a2, b1 - b2);
};

describe("Seikan example (docs/connectivity.md)", () => {
  test("per, freight included: Shinkansen and conventional", () => {
    const result = run(seikan, { gaugeMode: "per", includeFreight: true });
    expect(result.count).toBe(2);
    const { primary, secondary } = result;
    const shinkansen = primary[S.shinkansenHonshu]!;
    const conventional = primary[S.conventionalHonshu]!;
    expect(shinkansen).not.toBe(conventional);
    expect(primary[S.shinkansenHokkaido]).toBe(shinkansen);
    expect(primary[S.freight]).toBe(conventional);
    expect(primary[S.conventionalHokkaido]).toBe(conventional);
    // The dual-gauge block belongs to both networks.
    expect([primary[S.dualGauge], secondary[S.dualGauge]].toSorted((a, b) => a! - b!)).toEqual(
      [shinkansen, conventional].toSorted((a, b) => a - b),
    );
    expect(secondary[S.shinkansenHonshu]).toBe(-1);
  });

  test("per, freight excluded: conventional splits into Honshu and Hokkaido", () => {
    const result = run(seikan, { gaugeMode: "per", includeFreight: false });
    expect(result.count).toBe(3);
    const { primary, secondary } = result;
    expect(primary[S.freight]).toBe(-1);
    expect(primary[S.conventionalHonshu]).not.toBe(primary[S.conventionalHokkaido]);
    expect(primary[S.shinkansenHonshu]).toBe(primary[S.shinkansenHokkaido]);
    const dual = [primary[S.dualGauge], secondary[S.dualGauge]];
    expect(dual).toContain(primary[S.shinkansenHonshu]!);
    expect(dual).toContain(primary[S.conventionalHokkaido]!);
    expect(dual).not.toContain(primary[S.conventionalHonshu]!);
  });

  for (const gaugeMode of ["dual"] as const) {
    test(`${gaugeMode}: one network`, () => {
      const result = run(seikan, { gaugeMode });
      expect(result.count).toBe(1);
      expect([...result.primary]).toEqual([0, 0, 0, 0, 0, 0]);
      expect([...result.secondary]).toEqual([-1, -1, -1, -1, -1, -1]);
      expect(result.lengthM[0]).toBe(222_000);
      expect(result.gauges[0]).toBe(0b11);
      expect(result.blocks[0]).toBe(6);
    });
  }

  test("networks are ranked by length and named by their longest named line", () => {
    const graph = graphOf(seikan);
    const result = computeNetworks(graph, DEFAULT_RULES);
    // Conventional: 30 + 2 + 82 + 38 km; Shinkansen: 30 + 82 + 40 km.
    expect([...result.lengthM]).toEqual([152_000, 152_000]);
    // Equal lengths: the network holding the lower block index (block 0) ranks first.
    expect(result.primary[S.shinkansenHonshu]).toBe(0);
    expect(graph.meta.names[result.name[0]!]).toBe("海峡線");
    expect(graph.meta.names[result.name[1]!]).toBe("海峡線");
    expect([...result.gauges]).toEqual([0b10, 0b01]);
    expect([...result.blocks]).toEqual([3, 4]);
  });
});

describe("links and switches", () => {
  test("a diamond crossing is not a link, so crossing tracks stay apart", () => {
    // Two 1067 mm tracks cross at grade; the pipeline publishes no link between them.
    const crossing: GraphInput = {
      gauges: ["1067"],
      kinds: ["rail", "tram"],
      blocks: [
        { gauges: ["1067"], name: "予讃線", lengthM: 1000, kind: "rail" },
        { gauges: ["1067"], name: "伊予鉄道", lengthM: 1000, kind: "tram" },
      ],
      links: [],
    };
    for (const gaugeMode of ["per", "dual"] as const) {
      expect(run(crossing, { gaugeMode }).count).toBe(2);
    }
  });

  const cases: [string, Partial<GraphInput["blocks"][number]>, Partial<Rules>, Partial<Rules>][] = [
    [
      "suspended",
      { status: STATUS_SUSPENDED },
      { includeSuspended: false },
      { includeSuspended: true },
    ],
    ["siding", { flags: FLAG_SIDING }, { includeSidings: false }, { includeSidings: true }],
    ["tram", { kind: "tram" }, { includeTram: false }, { includeTram: true }],
    ["isolated", { flags: FLAG_ISOLATED }, { includeIsolated: false }, { includeIsolated: true }],
  ];
  for (const [label, attributes, off, on] of cases) {
    test(`a disabled ${label} block is excluded and splits the network`, () => {
      for (const gaugeMode of ["per", "dual"] as const) {
        const disabled = run(chain(attributes), { gaugeMode, ...off });
        expect(disabled.count).toBe(2);
        expect(disabled.primary[1]).toBe(-1);
        expect(disabled.secondary[1]).toBe(-1);
        expect([...disabled.lengthM]).toEqual([100, 100]);
        expect(disabled.blocks[0]! + disabled.blocks[1]!).toBe(2);

        const enabled = run(chain(attributes), { gaugeMode, ...on });
        expect(enabled.count).toBe(1);
        expect(enabled.lengthM[0]).toBeCloseTo(210);
      }
    });
  }

  test("default rules exclude suspended blocks only", () => {
    expect(run(chain({ status: STATUS_SUSPENDED })).count).toBe(2);
    expect(run(chain({ flags: FLAG_SIDING | FLAG_LINEAR_MOTOR })).count).toBe(1);
    expect(run(chain({ kind: "tram" })).count).toBe(1);
  });

  test("splitLinear keeps linear-motor track apart from other track", () => {
    const linear = chain({ flags: FLAG_LINEAR_MOTOR });
    expect(run(linear).count).toBe(1);
    const split = run(linear, { splitLinear: true });
    expect(split.count).toBe(3);
    expect(split.primary[1]).not.toBe(-1);
    const twoLinear: GraphInput = {
      ...linear,
      blocks: linear.blocks.map((block, i) =>
        i === 0 ? block : { ...block, flags: FLAG_LINEAR_MOTOR },
      ),
    };
    expect(run(twoLinear, { splitLinear: true }).count).toBe(2);
  });

  test("powerMode splits by current or by system", () => {
    const powers = ["dc:600:rail", "dc:1500:contact_line", "ac:20000:50:contact_line", "none"];
    const line = (keys: string[][]): GraphInput => ({
      gauges: ["1067"],
      powers,
      kinds: ["rail"],
      blocks: keys.map((p, i) => ({
        gauges: ["1067"],
        powers: p,
        name: `L${i}`,
        lengthM: 10,
        kind: "rail",
      })),
      links: keys.slice(1).map((_, i) => [i, i + 1] as const),
    });
    // 600 V third rail - 1500 V overhead - 20 kV AC - none
    const mixed = line([
      ["dc:600:rail"],
      ["dc:1500:contact_line"],
      ["ac:20000:50:contact_line"],
      ["none"],
    ]);
    expect(run(mixed).count).toBe(1);
    expect(run(mixed, { powerMode: "current" }).count).toBe(3);
    expect(run(mixed, { powerMode: "system" }).count).toBe(4);
    // A block with two systems joins both neighbours.
    const dual = line([
      ["dc:1500:contact_line"],
      ["dc:1500:contact_line", "ac:20000:50:contact_line"],
      ["ac:20000:50:contact_line"],
    ]);
    expect(run(dual, { powerMode: "system" }).count).toBe(1);
  });

  test("per and dual keep different gauges apart", () => {
    const mixed = chain({ gauges: ["1372"] });
    expect(run(mixed, { gaugeMode: "per" }).count).toBe(3);
    expect(run(mixed, { gaugeMode: "dual" }).count).toBe(3);
  });

  test("a dual-gauge block bridges networks in dual mode only", () => {
    const bridged = chain({ gauges: ["1067", "1372"] });
    bridged.blocks = [
      bridged.blocks[0]!,
      bridged.blocks[1]!,
      { ...bridged.blocks[2]!, gauges: ["1372"] },
    ];
    const per = run(bridged, { gaugeMode: "per" });
    expect(per.count).toBe(2);
    expect(per.primary[1]).not.toBe(-1);
    expect(per.secondary[1]).not.toBe(-1);
    expect(per.primary[1]).not.toBe(per.secondary[1]);
    expect(run(bridged, { gaugeMode: "dual" }).count).toBe(1);
  });

  test("networks without a named block have no name", () => {
    const result = run({
      gauges: ["1067"],
      kinds: ["rail"],
      blocks: [{ gauges: ["1067"], lengthM: 5, kind: "rail" }],
      links: [],
    });
    expect([...result.name]).toEqual([-1]);
  });
});

test("popcount32 counts all 32 bits", () => {
  expect(popcount32(0)).toBe(0);
  expect(popcount32(0b1011)).toBe(3);
  expect(popcount32(0xff_ff_ff_ff)).toBe(32);
  expect(popcount32(0x80_00_00_00)).toBe(1);
});

describe("colours", () => {
  test("under the default rules, near networks take hand-picked colours that do not clash", () => {
    // The Seikan blocks all sit at one point, so every network is near every other.
    const result = run(seikan);
    const colors = [...result.color].filter((_, net) => result.lengthM[net]! >= SMALL_NETWORK_M);
    expect(colors[0]).toBe(0);
    expect(new Set(colors).size).toBe(colors.length);
    for (const color of colors) expect(color).toBeLessThan(REFERENCE_COLORS);
    for (const [i, a] of colors.entries()) {
      for (const b of colors.slice(i + 1)) expect(oklabDistance(a, b)).toBeGreaterThanOrEqual(0.2);
    }
  });

  test("networks whose block boxes lie within 10 km take colours that do not clash", () => {
    // Three unlinked 1067 mm lines: two side by side and one 5 km off.
    const result = run({
      gauges: ["1067"],
      kinds: ["rail"],
      blocks: [
        { gauges: ["1067"], name: "A", lengthM: 40_000, kind: "rail", bbox: at(139.7) },
        { gauges: ["1067"], name: "B", lengthM: 30_000, kind: "rail", bbox: at(139.71) },
        { gauges: ["1067"], name: "C", lengthM: 20_000, kind: "rail", bbox: at(139.775) },
      ],
      links: [],
    });
    const [a, b, c] = [...result.color] as [number, number, number];
    expect(oklabDistance(a, b)).toBeGreaterThanOrEqual(0.2);
    expect(oklabDistance(a, c)).toBeGreaterThanOrEqual(0.2);
    expect(oklabDistance(b, c)).toBeGreaterThanOrEqual(0.2);
  });

  test("a network near a longer one avoids its colour where rank colours would clash", () => {
    // Twelve unlinked lines, longest first, 1 degree apart, except that the shortest
    // lies beside the longest. Rank colours 0 (#e6194b) and 11 (#c2185b) clash.
    expect(oklabDistance(0, 11)).toBeLessThan(0.2);
    const lons = [130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 130.011];
    const result = run({
      gauges: ["1067"],
      kinds: ["rail"],
      blocks: lons.map((lon, i) => ({
        gauges: ["1067"],
        name: `L${i}`,
        lengthM: 50_000 - i * 1000,
        kind: "rail",
        bbox: at(lon),
      })),
      links: [],
    });
    expect(result.color[0]).toBe(0);
    expect(oklabDistance(result.color[0]!, result.color[11]!)).toBeGreaterThanOrEqual(0.2);
  });

  test("a network the rules create avoids the colour of a reference network beside it", () => {
    // A 1.5 km line (grey under the default rules) with a suspended 1 km extension,
    // beside a 40 km line. With suspended track, the short line grows past 2 km.
    const graph = graphOf({
      gauges: ["1067"],
      kinds: ["rail"],
      blocks: [
        { gauges: ["1067"], name: "Big", lengthM: 40_000, kind: "rail", bbox: at(139.7) },
        { gauges: ["1067"], name: "Small", lengthM: 1500, kind: "rail", bbox: at(139.705) },
        {
          gauges: ["1067"],
          name: "Suspended",
          lengthM: 1000,
          kind: "rail",
          status: STATUS_SUSPENDED,
          bbox: at(139.705),
        },
      ],
      links: [[1, 2]],
    });
    const before = computeNetworks(graph, DEFAULT_RULES);
    const after = computeNetworks(graph, { ...DEFAULT_RULES, includeSuspended: true });
    expect(colorOf(after, 0)).toBe(colorOf(before, 0));
    expect(after.lengthM[after.primary[1]!]).toBeGreaterThanOrEqual(SMALL_NETWORK_M);
    // The hash picks among colours whose clash is within 0.1 of none: 0.1 or more apart.
    expect(oklabDistance(colorOf(after, 0), colorOf(after, 1))).toBeGreaterThanOrEqual(0.1);
  });

  test("a rule change keeps the colours of the networks it leaves alone", () => {
    const graph = graphOf(seikan);
    const before = computeNetworks(graph, DEFAULT_RULES);
    const after = computeNetworks(graph, { ...DEFAULT_RULES, includeFreight: false });
    // The Shinkansen network does not change; the conventional one splits in two.
    expect(colorOf(after, S.shinkansenHonshu)).toBe(colorOf(before, S.shinkansenHonshu));
    const conventional = colorOf(before, S.conventionalHokkaido);
    const pieces = [colorOf(after, S.conventionalHonshu), colorOf(after, S.conventionalHokkaido)];
    // The piece with the anchor (道南いさりび鉄道線, the longest single-gauge block)
    // keeps the colour; the other takes one that neither network had.
    expect(pieces[1]).toBe(conventional);
    expect(pieces[0]).not.toBe(conventional);
    expect(pieces[0]).not.toBe(colorOf(before, S.shinkansenHonshu));
  });

  test("on a random graph, every network a rule change leaves alone keeps its colour", () => {
    const graph = graphOf(randomGraph(2_000, 2_400, 7));
    const variants: Partial<Rules>[] = [
      { includeSuspended: true },
      { includeFreight: false },
      { includeSidings: false },
      { includeTram: false },
      { includeIsolated: true },
      { powerMode: "current" },
      { powerMode: "system" },
      { splitLinear: true },
      { includeFreight: false, includeIsolated: true, powerMode: "system" },
    ];
    for (const gaugeMode of ["per", "dual"] as const) {
      const base = computeNetworks(graph, { ...DEFAULT_RULES, gaugeMode });
      const baseColors = colorsBySignature(base);
      let kept = 0;
      for (const variant of variants) {
        const other = computeNetworks(graph, { ...DEFAULT_RULES, gaugeMode, ...variant });
        for (const [signature, color] of colorsBySignature(other)) {
          const was = baseColors.get(signature);
          if (was === undefined) continue;
          expect(color).toBe(was);
          kept++;
        }
      }
      expect(kept).toBeGreaterThan(100);
    }
  });
});

/** Near pairs of unlinked blocks with these boxes, each its own network unless grouped. */
function pairsOf(boxes: [number, number, number, number][], groups?: number[]) {
  const graph = graphOf({
    gauges: ["1067"],
    kinds: ["rail"],
    blocks: boxes.map((bbox) => ({ gauges: ["1067"], lengthM: 100, kind: "rail", bbox })),
    links: [],
  });
  const first = Int32Array.from(groups ?? boxes.map((_, b) => b));
  const pairs = nearBlockPairs(graph, first, new Int32Array(boxes.length).fill(-1));
  return [...pairs.a].map((a, i) => [a, pairs.b[i]!, pairs.weight[i]!] as const);
}

describe("nearBlockPairs", () => {
  test("finds boxes across a grid cell edge once, weighted by their gap", () => {
    // Two boxes on both sides of 140 degrees, each spanning several grid cells, and a
    // third 0.05 degrees (about 4.5 km) east of the second and 18 km east of the first.
    const pairs = pairsOf([
      [139.85, 35.5, 139.999, 35.95],
      [140.001, 35.5, 140.15, 35.95],
      [140.2, 35.5, 140.21, 35.95],
    ]);
    expect(pairs.map(([a, b]) => [a, b])).toEqual([
      [0, 1],
      [1, 2],
    ]);
    expect(pairs[0]![2]).toBe(1);
    expect(pairs[1]![2]).toBeGreaterThan(0);
    expect(pairs[1]![2]).toBeLessThan(1);
  });

  test("leaves out boxes 10 km or more apart and blocks of the same networks", () => {
    // About 11 km apart in latitude.
    expect(pairsOf([at(139.7), [139.7, 35.9, 139.71, 35.91]])).toEqual([]);
    expect(pairsOf([at(139.7), at(139.7)], [3, 3])).toEqual([]);
  });
});

/** Colour per network, keyed by its gauges and blocks. */
function colorsBySignature(result: NetworkResult): Map<string, number> {
  const members: number[][] = Array.from({ length: result.count }, () => []);
  for (let b = 0; b < result.primary.length; b++) {
    if (result.primary[b]! >= 0) members[result.primary[b]!]!.push(b);
    if (result.secondary[b]! >= 0) members[result.secondary[b]!]!.push(b);
  }
  return new Map(
    members.map((blocks, net) => [`${result.gauges[net]}:${blocks.join(",")}`, result.color[net]!]),
  );
}

/** A box a few kilometres across, somewhere in about 200 km, so that some are near. */
function box(x: number, y: number): [number, number, number, number] {
  const lon = 138 + 2 * x;
  const lat = 35 + 2 * y;
  return [lon, lat, lon + 0.03, lat + 0.03];
}

/** A deterministic random graph of short chains joined now and then. */
function randomGraph(nblocks: number, nlinks: number, seed: number): GraphInput {
  let state = seed;
  const random = () => {
    state = (Math.imul(state, 1_103_515_245) + 12_345) >>> 0;
    return state / 2 ** 32;
  };
  const pick = <T>(items: readonly T[]): T => items[Math.floor(random() * items.length)]!;
  const flagChoices = [
    0,
    0,
    0,
    0,
    FLAG_FREIGHT_ONLY,
    FLAG_SIDING,
    FLAG_LINEAR_MOTOR,
    FLAG_ISOLATED,
  ];
  const blocks = Array.from({ length: nblocks }, () => ({
    gauges: random() < 0.1 ? ["1067", "1435"] : [pick(["1067", "1435", "1372"])],
    powers: [pick(["dc:1500:contact_line", "ac:20000:50:contact_line", "none"])],
    lengthM: Math.round(random() * 20_000) + 100,
    kind: random() < 0.1 ? "tram" : "rail",
    status: random() < 0.05 ? STATUS_SUSPENDED : 0,
    flags: pick(flagChoices),
    bbox: box(random(), random()),
  }));
  const links: [number, number][] = [];
  for (let i = 0; i < nlinks; i++) {
    const a = Math.floor(random() * nblocks);
    const b = Math.min(nblocks - 1, a + 1 + Math.floor(random() * (random() < 0.05 ? 500 : 3)));
    if (a !== b) links.push([a, b]);
  }
  return {
    gauges: ["1067", "1372", "1435"],
    powers: ["dc:1500:contact_line", "ac:20000:50:contact_line", "none"],
    kinds: ["rail", "tram"],
    blocks,
    links,
  };
}
