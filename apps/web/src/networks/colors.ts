// Network colours (docs/web.md#地図): nearby networks get colours far apart, and a rule
// change keeps the colour of every network it leaves alone (owner, 2026-12-10 02:27 UTC).
//
// The colours start from the networks under the default rules (the reference). Longest
// first, each takes the hand-picked colour that clashes least with the reference networks
// near it that already have one (owner, 2026-12-18 18:09 UTC). Under other rules, a
// network whose anchor is that of a reference network of SMALL_NETWORK_M or more keeps
// that network's colour; any other takes
// one of the palette colours that clash least with the reference networks near its own
// blocks, chosen by a hash of its anchor. Two such new networks side by side can still
// share a colour: looking at each other would make a colour depend on other networks
// that the same rule change creates, and a later change would then recolour it.

import type { Graph } from "../graph/format.ts";
import { PALETTE_OKLAB, PALETTE_SIZE, REFERENCE_COLORS, SMALL_NETWORK_M } from "../map/palette.ts";
import type { NetworkResult } from "./compute.ts";

/** Block boxes at most this far apart (metres) are fully near. */
const NEAR_M = 2_000;
/** From NEAR_M, nearness falls linearly to nothing at this distance. */
const FAR_M = 10_000;
/** Colours at least this far apart (OKLab) do not clash. */
const ENOUGH = 0.2;
/** A new network picks among the colours whose clash is within this of the least. */
const SLACK = 0.1;
/** Grid cell for finding near blocks, in degrees: about FAR_M across in Japan. */
const CELL_DEG = 0.1;
const M_PER_DEG_LAT = 110_574;
const M_PER_DEG_LON_EQUATOR = 111_320;

/** Clash of colour a beside colour b: how far they fall short of ENOUGH. */
const CLASH = (() => {
  const clash = new Float64Array(PALETTE_SIZE * PALETTE_SIZE);
  for (let a = 0; a < PALETTE_SIZE; a++) {
    for (let b = 0; b < PALETTE_SIZE; b++) {
      const [l1, a1, b1] = PALETTE_OKLAB[a]!;
      const [l2, a2, b2] = PALETTE_OKLAB[b]!;
      // Math.sqrt is correctly rounded, so the table is the same in every engine.
      const [dl, da, db] = [l1 - l2, a1 - a2, b1 - b2];
      const distance = Math.sqrt(dl * dl + da * da + db * db);
      clash[a * PALETTE_SIZE + b] = Math.max(0, ENOUGH - distance);
    }
  }
  return clash;
})();

/** How near two blocks are, from the gap between their boxes: 1 down to 0. */
const nearness = (gapM: number): number =>
  gapM <= NEAR_M ? 1 : gapM >= FAR_M ? 0 : (FAR_M - gapM) / (FAR_M - NEAR_M);

/** Pairs of distinct blocks that are near, with their nearness. */
export interface NearPairs {
  a: Uint32Array;
  b: Uint32Array;
  weight: Float32Array;
}

/**
 * Every pair of blocks whose boxes (graph.bin `bbox`) lie less than FAR_M apart, except
 * pairs with the same `first` and the same `second` value. A box is larger than its
 * track, so this finds every near pair and some that are not.
 */
export function nearBlockPairs(graph: Graph, first: Int32Array, second: Int32Array): NearPairs {
  const { bbox, nblocks } = graph;
  // Metres per degree of longitude at each block's middle latitude, rounded so that the
  // engine's Math.cos cannot change a result.
  const lonScale = new Float64Array(nblocks);
  for (let b = 0; b < nblocks; b++) {
    const lat = (bbox[4 * b + 1]! + bbox[4 * b + 3]!) / 2;
    lonScale[b] = Math.round(M_PER_DEG_LON_EQUATOR * Math.cos((lat * Math.PI) / 180));
  }
  const cellX = (lon: number) => Math.floor((lon + 180) / CELL_DEG);
  const cellY = (lat: number) => Math.floor((lat + 90) / CELL_DEG);
  // Each block goes into every cell its box touches; a sorted list of (cell, block).
  const keys: number[] = [];
  const members: number[] = [];
  const columns = Math.ceil(360 / CELL_DEG) + 1;
  for (let b = 0; b < nblocks; b++) {
    for (let x = cellX(bbox[4 * b]!); x <= cellX(bbox[4 * b + 2]!); x++) {
      for (let y = cellY(bbox[4 * b + 1]!); y <= cellY(bbox[4 * b + 3]!); y++) {
        keys.push(y * columns + x);
        members.push(b);
      }
    }
  }
  const order = Uint32Array.from(keys.keys());
  // Sorts the fresh array in place: TypedArray#toSorted is missing from Firefox 114, which
  // Vite's default build target still includes.
  order.sort((i, j) => keys[i]! - keys[j]! || i - j);
  const cellKeys = Float64Array.from(order, (i) => keys[i]!);
  const cellBlocks = Uint32Array.from(order, (i) => members[i]!);
  const firstAt = (key: number): number => {
    let lo = 0;
    let hi = cellKeys.length;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (cellKeys[mid]! < key) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  };

  let pairA = new Uint32Array(1 << 16);
  let pairB = new Uint32Array(1 << 16);
  let weight = new Float32Array(1 << 16);
  let pairs = 0;
  const seen = new Int32Array(nblocks).fill(-1);
  for (let a = 0; a < nblocks; a++) {
    const padLon = FAR_M / lonScale[a]!;
    const padLat = FAR_M / M_PER_DEG_LAT;
    const y0 = cellY(bbox[4 * a + 1]! - padLat);
    const y1 = cellY(bbox[4 * a + 3]! + padLat);
    const x0 = cellX(bbox[4 * a]! - padLon);
    const x1 = cellX(bbox[4 * a + 2]! + padLon);
    for (let y = y0; y <= y1; y++) {
      // Cells of one row are consecutive keys.
      const end = y * columns + x1;
      for (let i = firstAt(y * columns + x0); i < cellKeys.length && cellKeys[i]! <= end; i++) {
        const b = cellBlocks[i]!;
        if (b <= a || seen[b] === a) continue;
        seen[b] = a;
        if (first[a] === first[b] && second[a] === second[b]) continue;
        const dx = Math.max(0, bbox[4 * a]! - bbox[4 * b + 2]!, bbox[4 * b]! - bbox[4 * a + 2]!);
        const dy = Math.max(
          0,
          bbox[4 * a + 1]! - bbox[4 * b + 3]!,
          bbox[4 * b + 1]! - bbox[4 * a + 3]!,
        );
        const mx = dx * lonScale[a]!;
        const my = dy * M_PER_DEG_LAT;
        const gap = Math.sqrt(mx * mx + my * my);
        const w = nearness(gap);
        if (w <= 0) continue;
        if (pairs === pairA.length) {
          pairA = grow(pairA, new Uint32Array(pairs * 2));
          pairB = grow(pairB, new Uint32Array(pairs * 2));
          weight = grow(weight, new Float32Array(pairs * 2));
        }
        pairA[pairs] = a;
        pairB[pairs] = b;
        weight[pairs] = w;
        pairs++;
      }
    }
  }
  return {
    a: pairA.subarray(0, pairs),
    b: pairB.subarray(0, pairs),
    weight: weight.subarray(0, pairs),
  };
}

function grow<T extends Uint32Array | Float32Array>(from: T, to: T): T {
  to.set(from);
  return to;
}

/** The colours of the networks under the default rules. */
export interface ColorReference {
  /** Anchor key of each reference network to its colour. */
  byAnchor: Map<number, number>;
  /**
   * Per block and hand-picked colour: how near the nearest coloured reference network of
   * that colour is.
   */
  nearColor: Float32Array;
}

const coloured = (result: NetworkResult, net: number): boolean =>
  net >= 0 && result.lengthM[net]! >= SMALL_NETWORK_M;

/** Colours the reference networks: `result` and `anchor` are those of the default rules. */
export function colorReference(
  graph: Graph,
  result: NetworkResult,
  anchor: Int32Array,
): ColorReference {
  const count = result.count;
  const { primary, secondary } = result;
  // Blocks in the same networks add nothing: each already marks its own networks.
  const pairs = nearBlockPairs(graph, primary, secondary);

  // Per pair of coloured networks, their greatest nearness.
  const pairNearness = new Map<number, number>();
  const join = (x: number, y: number, w: number) => {
    if (x === y || !coloured(result, x) || !coloured(result, y)) return;
    const key = Math.min(x, y) * count + Math.max(x, y);
    if ((pairNearness.get(key) ?? 0) < w) pairNearness.set(key, w);
  };
  for (let i = 0; i < pairs.a.length; i++) {
    const a = pairs.a[i]!;
    const b = pairs.b[i]!;
    const w = pairs.weight[i]!;
    join(primary[a]!, primary[b]!, w);
    join(primary[a]!, secondary[b]!, w);
    join(secondary[a]!, primary[b]!, w);
    join(secondary[a]!, secondary[b]!, w);
  }
  // A block of two gauges holds two networks in one place.
  for (let b = 0; b < primary.length; b++) join(primary[b]!, secondary[b]!, 1);
  const neighbours: [net: number, w: number][][] = Array.from({ length: count }, () => []);
  for (const [key, w] of pairNearness) {
    const x = Math.floor(key / count);
    const y = key % count;
    neighbours[x]!.push([y, w]);
    neighbours[y]!.push([x, w]);
  }

  // Longest first: the least worst clash with the coloured neighbours, then the least
  // total clash, then the colour used least so far, then the earlier one.
  const color = new Int32Array(count);
  const used = new Uint32Array(REFERENCE_COLORS);
  for (let net = 0; net < count; net++) {
    if (!coloured(result, net)) continue;
    let best = 0;
    let bestWorst = Infinity;
    let bestTotal = Infinity;
    for (let c = 0; c < REFERENCE_COLORS; c++) {
      let worst = 0;
      let total = 0;
      for (const [other, w] of neighbours[net]!) {
        if (other >= net) continue;
        const clash = w * CLASH[c * PALETTE_SIZE + color[other]!]!;
        total += clash;
        if (clash > worst) worst = clash;
      }
      if (
        worst < bestWorst ||
        (worst === bestWorst &&
          (total < bestTotal || (total === bestTotal && used[c]! < used[best]!)))
      ) {
        best = c;
        bestWorst = worst;
        bestTotal = total;
      }
    }
    color[net] = best;
    used[best] = used[best]! + 1;
  }

  // Only coloured networks pass on their colour: a small one's anchor can belong to a
  // network that grows past SMALL_NETWORK_M under other rules, which must then choose.
  const byAnchor = new Map<number, number>();
  for (let net = 0; net < count; net++) {
    if (coloured(result, net)) byAnchor.set(anchor[net]!, color[net]!);
  }

  const nearColor = new Float32Array(primary.length * REFERENCE_COLORS);
  const mark = (block: number, net: number, w: number) => {
    if (!coloured(result, net)) return;
    const i = block * REFERENCE_COLORS + color[net]!;
    if (nearColor[i]! < w) nearColor[i] = w;
  };
  for (let b = 0; b < primary.length; b++) {
    mark(b, primary[b]!, 1);
    mark(b, secondary[b]!, 1);
  }
  for (let i = 0; i < pairs.a.length; i++) {
    const a = pairs.a[i]!;
    const b = pairs.b[i]!;
    const w = pairs.weight[i]!;
    mark(a, primary[b]!, w);
    mark(a, secondary[b]!, w);
    mark(b, primary[a]!, w);
    mark(b, secondary[a]!, w);
  }
  return { byAnchor, nearColor };
}

/** Colour per network of `result`, an index into the palette (src/map/palette.ts). */
export function networkColorIndices(
  result: NetworkResult,
  anchor: Int32Array,
  reference: ColorReference,
): Int32Array {
  const { nearColor } = reference;
  // -1 for the networks still to colour; those drawn grey need no colour of their own.
  const color = new Int32Array(result.count);
  for (let net = 0; net < result.count; net++) {
    color[net] = coloured(result, net) ? (reference.byAnchor.get(anchor[net]!) ?? -1) : 0;
  }
  // Per network still to colour and hand-picked colour: how near the nearest reference
  // network of that colour is.
  const near = new Float32Array(result.count * REFERENCE_COLORS);
  const take = (net: number, block: number) => {
    if (net < 0 || color[net] !== -1) return;
    for (let c = 0; c < REFERENCE_COLORS; c++) {
      const w = nearColor[block * REFERENCE_COLORS + c]!;
      if (near[net * REFERENCE_COLORS + c]! < w) near[net * REFERENCE_COLORS + c] = w;
    }
  };
  for (let b = 0; b < result.primary.length; b++) {
    take(result.primary[b]!, b);
    take(result.secondary[b]!, b);
  }

  const worst = new Float64Array(PALETTE_SIZE);
  const choices: number[] = [];
  for (let net = 0; net < result.count; net++) {
    if (color[net] !== -1) continue;
    let least = Infinity;
    for (let c = 0; c < PALETTE_SIZE; c++) {
      let w = 0;
      for (let k = 0; k < REFERENCE_COLORS; k++) {
        w = Math.max(w, near[net * REFERENCE_COLORS + k]! * CLASH[c * PALETTE_SIZE + k]!);
      }
      worst[c] = w;
      least = Math.min(least, w);
    }
    choices.length = 0;
    for (let c = 0; c < PALETTE_SIZE; c++) if (worst[c]! <= least + SLACK) choices.push(c);
    color[net] = choices[hashKey(anchor[net]!) % choices.length]!;
  }
  return color;
}

/** An integer hash (lowbias32), so that nearby keys spread over the colours. */
function hashKey(key: number): number {
  let h = key >>> 0;
  h ^= h >>> 16;
  h = Math.imul(h, 0x7f_eb_35_2d);
  h ^= h >>> 15;
  h = Math.imul(h, 0x84_6c_a6_8b);
  h ^= h >>> 16;
  return h >>> 0;
}
