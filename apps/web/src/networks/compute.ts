// Network computation: union-find over enabled blocks, or over (block, gauge) nodes
// in "per" mode (docs/connectivity.md#ルール). Pure and synchronous; the app runs
// it in a Web Worker (worker.ts).

import {
  FLAG_FREIGHT_ONLY,
  FLAG_ISOLATED,
  FLAG_LINEAR_MOTOR,
  FLAG_SIDING,
  NO_NAME,
  STATUS_SUSPENDED,
  powerCurrent,
  type Graph,
} from "../graph/format.ts";
import { DEFAULT_RULES, type Rules } from "./rules.ts";

/**
 * Networks are numbered by rank: 0 is the longest. Ties go to the network holding the
 * lowest block index, so the numbering is deterministic for a graph and rules.
 */
export interface NetworkResult {
  count: number;
  /** Per block: its network, or -1 when the rules disable the block. */
  primary: Int32Array;
  /** Per block: its second network ("per" mode, multi-gauge blocks), or -1. */
  secondary: Int32Array;
  /** Per network: total length of its blocks in metres. */
  lengthM: Float64Array;
  /** Per network: index into meta.names of its longest named line, or -1. */
  name: Int32Array;
  /** Per network: gauge bitmask of its nodes. */
  gauges: Uint32Array;
  /** Per network: number of blocks in it. */
  blocks: Uint32Array;
  /**
   * Per network: its colour, an index into the palette (src/map/palette.ts). It depends
   * only on the network's own tracks, so a rule change keeps the colour of every network
   * it leaves alone (see `networkColorIndices`).
   */
  color: Int32Array;
}

/** Whether the rules enable a block: it passes every `include*` switch. */
export function blockFilter(graph: Graph, rules: Rules): (block: number) => boolean {
  const excludedFlags =
    (rules.includeFreight ? 0 : FLAG_FREIGHT_ONLY) |
    (rules.includeSidings ? 0 : FLAG_SIDING) |
    (rules.includeIsolated ? 0 : FLAG_ISOLATED);
  const tram = rules.includeTram ? -1 : graph.meta.kinds.indexOf("tram");
  const { status, flags, kind } = graph;
  return (b) =>
    (rules.includeSuspended || status[b] !== STATUS_SUSPENDED) &&
    (flags[b]! & excludedFlags) === 0 &&
    kind[b] !== tram;
}

/**
 * Per block, the bitmask two linked blocks must share for a car to run on: the
 * electrification keys ("system"), their currents ("current"), or undefined ("any").
 */
export function powerMasks(graph: Graph, rules: Rules): Uint32Array | undefined {
  if (rules.powerMode === "any") return undefined;
  if (rules.powerMode === "system") return graph.power;
  const currents = [...new Set(graph.meta.powers.map(powerCurrent))];
  // Sorts the fresh array in place: Array#toSorted is missing from Firefox 114, which
  // Vite's default build target still includes.
  currents.sort();
  const bitOf = graph.meta.powers.map((key) => 1 << currents.indexOf(powerCurrent(key)));
  const masks = new Uint32Array(graph.nblocks);
  for (let b = 0; b < graph.nblocks; b++) {
    let mask = 0;
    let remaining = graph.power[b]!;
    while (remaining !== 0) {
      const low = remaining & -remaining;
      mask |= bitOf[31 - Math.clz32(low)]!;
      remaining ^= low;
    }
    masks[b] = mask;
  }
  return masks;
}

/**
 * Whether a link lets the same car run on: the electrification and the drive match as
 * far as the rules require (docs/connectivity.md#ルール).
 */
export function linkFilter(graph: Graph, rules: Rules): (a: number, b: number) => boolean {
  const power = powerMasks(graph, rules);
  const linear = rules.splitLinear ? FLAG_LINEAR_MOTOR : 0;
  const { flags } = graph;
  return (a, b) =>
    (power === undefined || (power[a]! & power[b]!) !== 0) &&
    ((flags[a]! ^ flags[b]!) & linear) === 0;
}

export function popcount32(value: number): number {
  let v = value - ((value >>> 1) & 0x55_55_55_55);
  v = (v & 0x33_33_33_33) + ((v >>> 2) & 0x33_33_33_33);
  return (((v + (v >>> 4)) & 0x0f_0f_0f_0f) * 0x01_01_01_01) >>> 24;
}

function find(parent: Int32Array, node: number): number {
  let x = node;
  while (parent[x] !== x) {
    const grand = parent[parent[x]!]!;
    parent[x] = grand;
    x = grand;
  }
  return x;
}

function union(parent: Int32Array, size: Uint32Array, a: number, b: number): void {
  let ra = find(parent, a);
  let rb = find(parent, b);
  if (ra === rb) return;
  if (size[ra]! < size[rb]!) [ra, rb] = [rb, ra];
  parent[rb] = ra;
  size[ra] = size[ra]! + size[rb]!;
}

export function computeNetworks(graph: Graph, rules: Rules): NetworkResult {
  const { result, anchor } = partition(graph, rules);
  let reference = references.get(graph);
  if (reference === undefined) {
    const defaults = partition(graph, DEFAULT_RULES);
    reference = colorReference(defaults.result, defaults.anchor);
    references.set(graph, reference);
  }
  result.color = networkColorIndices(graph, result, anchor, reference);
  return result;
}

/** The networks without their colours, and per network (by rank) its anchor key. */
function partition(graph: Graph, rules: Rules): { result: NetworkResult; anchor: Int32Array } {
  const { nblocks, nlinks, gauges, links } = graph;
  const perGauge = rules.gaugeMode === "per";
  const enabled = blockFilter(graph, rules);
  const passable = linkFilter(graph, rules);

  // Nodes: one per enabled block, or one per gauge bit of an enabled block in "per"
  // mode (a block without gauge bits still gets one node, which joins nothing there).
  const nodeStart = new Uint32Array(nblocks + 1);
  let nodes = 0;
  for (let b = 0; b < nblocks; b++) {
    nodeStart[b] = nodes;
    if (enabled(b)) nodes += perGauge ? Math.max(1, popcount32(gauges[b]!)) : 1;
  }
  nodeStart[nblocks] = nodes;

  const parent = new Int32Array(nodes);
  for (let i = 0; i < nodes; i++) parent[i] = i;
  const size = new Uint32Array(nodes).fill(1);

  for (let i = 0; i < nlinks; i++) {
    const a = links[2 * i]!;
    const b = links[2 * i + 1]!;
    // A block without nodes is disabled.
    if (nodeStart[a] === nodeStart[a + 1] || nodeStart[b] === nodeStart[b + 1]) continue;
    if (!passable(a, b)) continue;
    const ga = gauges[a]!;
    const gb = gauges[b]!;
    if (rules.gaugeMode === "dual") {
      if ((ga & gb) !== 0) union(parent, size, nodeStart[a]!, nodeStart[b]!);
    } else {
      let common = ga & gb;
      while (common !== 0) {
        const bit = common & -common;
        const below = bit - 1;
        union(
          parent,
          size,
          nodeStart[a]! + popcount32(ga & below),
          nodeStart[b]! + popcount32(gb & below),
        );
        common ^= bit;
      }
    }
  }

  // Compact the roots into provisional network ids, in order of first block.
  const provisional = new Int32Array(nodes).fill(-1);
  const rootId = new Int32Array(nodes).fill(-1);
  let count = 0;
  for (let n = 0; n < nodes; n++) {
    const root = find(parent, n);
    if (rootId[root] === -1) rootId[root] = count++;
    provisional[n] = rootId[root]!;
  }

  const lengthM = new Float64Array(count);
  const netGauges = new Uint32Array(count);
  const netBlocks = new Uint32Array(count);
  const nodeBlock = new Uint32Array(nodes);
  // Anchor: the network's node on the longest block, preferring blocks that no rule
  // disables or cuts off by their own kind; ties go to the lowest key.
  const anchorKey = new Int32Array(count);
  const anchorStable = new Int8Array(count).fill(-1);
  const anchorLength = new Float64Array(count);
  const stable = stableBlock(graph);
  for (let b = 0; b < nblocks; b++) {
    const start = nodeStart[b]!;
    const end = nodeStart[b + 1]!;
    let remaining = gauges[b]!;
    const blockStable = stable(b) ? 1 : 0;
    const blockLength = graph.lengthM[b]!;
    for (let n = start; n < end; n++) {
      const net = provisional[n]!;
      // In "per" mode node n stands for the next gauge bit; otherwise for all of them.
      const bit = perGauge ? remaining & -remaining : remaining;
      remaining ^= bit;
      if (
        blockStable > anchorStable[net]! ||
        (blockStable === anchorStable[net]! && blockLength > anchorLength[net]!)
      ) {
        anchorKey[net] = nodeKey(b, bit);
        anchorStable[net] = blockStable;
        anchorLength[net] = blockLength;
      }
      netGauges[net] = (netGauges[net]! | bit) >>> 0;
      lengthM[net] = lengthM[net]! + graph.lengthM[b]!;
      netBlocks[net] = netBlocks[net]! + 1;
      nodeBlock[n] = b;
    }
  }

  // Rank by length, longest first; provisional ids already follow the first block.
  const order = new Uint32Array(count);
  for (let i = 0; i < count; i++) order[i] = i;
  order.sort((x, y) => lengthM[y]! - lengthM[x]! || x - y);
  const rank = new Int32Array(count);
  for (let r = 0; r < count; r++) rank[order[r]!] = r;

  const bestName = representativeNames(graph, count, provisional, nodeBlock, netBlocks);

  const result: NetworkResult = {
    count,
    primary: new Int32Array(nblocks).fill(-1),
    secondary: new Int32Array(nblocks).fill(-1),
    lengthM: new Float64Array(count),
    name: new Int32Array(count),
    gauges: new Uint32Array(count),
    blocks: new Uint32Array(count),
    color: new Int32Array(count),
  };
  const anchor = new Int32Array(count);
  for (let net = 0; net < count; net++) {
    const r = rank[net]!;
    anchor[r] = anchorKey[net]!;
    result.lengthM[r] = lengthM[net]!;
    result.name[r] = bestName[net]!;
    result.gauges[r] = netGauges[net]!;
    result.blocks[r] = netBlocks[net]!;
  }
  for (let b = 0; b < nblocks; b++) {
    const start = nodeStart[b]!;
    const end = nodeStart[b + 1]!;
    let first = -1;
    let second = -1;
    for (let n = start; n < end; n++) {
      const r = rank[provisional[n]!]!;
      if (first === -1 || r < first) {
        if (first !== -1 && first !== r) second = first;
        first = r;
      } else if (r !== first && (second === -1 || r < second)) {
        second = r;
      }
    }
    result.primary[b] = first;
    result.secondary[b] = second;
  }
  return { result, anchor };
}

/**
 * Key of the node of block `block` that stands for gauge bits `bits`: the block times
 * 32 plus the index of the lowest of them (0 without gauges). A multi-gauge block's
 * node in "dual" mode has the key of its first node in "per" mode.
 */
const nodeKey = (block: number, bits: number): number =>
  block * 32 + (bits === 0 ? 0 : 31 - Math.clz32(bits & -bits));

/**
 * Whether a block is never disabled by an `include*` switch and never cut off by its
 * linear-motor drive, so that an anchor on it survives those switches.
 */
function stableBlock(graph: Graph): (block: number) => boolean {
  const unstableFlags = FLAG_FREIGHT_ONLY | FLAG_SIDING | FLAG_ISOLATED | FLAG_LINEAR_MOTOR;
  const tram = graph.meta.kinds.indexOf("tram");
  const { status, flags, kind } = graph;
  return (b) =>
    status[b] !== STATUS_SUSPENDED && (flags[b]! & unstableFlags) === 0 && kind[b] !== tram;
}

/**
 * How many of the palette's first colours (the hand-picked ones and the first
 * golden-angle hues) a network can take when no reference network has its anchor.
 */
const PICKABLE_COLORS = 32;

/** The networks under the default rules, which the colours start from. */
interface ColorReference {
  /** Anchor key of each reference network to its colour: its rank. */
  byAnchor: Map<number, number>;
  /** Per block: bitmask of the pickable colours of the reference networks it is in. */
  blockColors: Uint32Array;
}

const references = new WeakMap<Graph, ColorReference>();

function colorReference(result: NetworkResult, anchor: Int32Array): ColorReference {
  const byAnchor = new Map<number, number>();
  for (let net = 0; net < result.count; net++) byAnchor.set(anchor[net]!, net);
  const blockColors = new Uint32Array(result.primary.length);
  for (let b = 0; b < blockColors.length; b++) {
    let mask = 0;
    for (const net of [result.primary[b]!, result.secondary[b]!]) {
      if (net >= 0 && net < PICKABLE_COLORS) mask |= 1 << net;
    }
    blockColors[b] = mask;
  }
  return { byAnchor, blockColors };
}

/**
 * Colour per network, from its own tracks only, so that a rule change keeps the colour
 * of every network it leaves alone (owner, 2026-12-10 02:27 UTC). A network whose anchor
 * is a reference network's anchor takes that network's colour; under the default rules
 * every network does, which gives the rank colours. Any other network, such as the part
 * of a split network without the anchor, takes one of the first 32 palette colours,
 * chosen by a hash of its anchor, skipping those of the reference networks its blocks
 * are in or linked to. All of this depends on the network's own blocks only; two new
 * networks side by side can still share a colour.
 */
function networkColorIndices(
  graph: Graph,
  result: NetworkResult,
  anchor: Int32Array,
  reference: ColorReference,
): Int32Array {
  const touched = new Uint32Array(result.count);
  for (let b = 0; b < result.primary.length; b++) {
    const mask = reference.blockColors[b]!;
    if (mask === 0) continue;
    const first = result.primary[b]!;
    const second = result.secondary[b]!;
    if (first >= 0) touched[first] = (touched[first]! | mask) >>> 0;
    if (second >= 0) touched[second] = (touched[second]! | mask) >>> 0;
  }
  // Also those of the blocks linked to its blocks, so that it does not take the colour
  // of a neighbour that kept its reference colour.
  const { links } = graph;
  for (let i = 0; i < graph.nlinks; i++) {
    const a = links[2 * i]!;
    const b = links[2 * i + 1]!;
    for (const [from, to] of [
      [a, b],
      [b, a],
    ] as const) {
      const mask = reference.blockColors[to]!;
      if (mask === 0) continue;
      const first = result.primary[from]!;
      const second = result.secondary[from]!;
      if (first >= 0) touched[first] = (touched[first]! | mask) >>> 0;
      if (second >= 0) touched[second] = (touched[second]! | mask) >>> 0;
    }
  }
  const all = 0xff_ff_ff_ff;
  const color = new Int32Array(result.count);
  for (let net = 0; net < result.count; net++) {
    const key = anchor[net]!;
    color[net] =
      reference.byAnchor.get(key) ?? pickColor(hashKey(key), (all & ~touched[net]!) >>> 0);
  }
  return color;
}

/** The `hash`-th (modulo their number) colour in `allowed`, or any one when it is empty. */
function pickColor(hash: number, allowed: number): number {
  const choices = popcount32(allowed);
  if (choices === 0) return hash % PICKABLE_COLORS;
  let skip = hash % choices;
  let remaining = allowed;
  for (;;) {
    const low = remaining & -remaining;
    if (skip === 0) return 31 - Math.clz32(low);
    skip--;
    remaining ^= low;
  }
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

/**
 * Per provisional network: the name with the largest total block length (ties go to
 * the lower name index), or -1. Groups the nodes by network with a counting sort, then
 * sums lengths per name in one scratch array.
 */
function representativeNames(
  graph: Graph,
  count: number,
  provisional: Int32Array,
  nodeBlock: Uint32Array,
  netBlocks: Uint32Array,
): Int32Array {
  const groupStart = new Uint32Array(count + 1);
  for (let net = 0; net < count; net++) groupStart[net + 1] = groupStart[net]! + netBlocks[net]!;
  const cursor = groupStart.slice(0, count);
  const grouped = new Uint32Array(provisional.length);
  for (let n = 0; n < provisional.length; n++) {
    const net = provisional[n]!;
    grouped[cursor[net]!] = nodeBlock[n]!;
    cursor[net] = cursor[net]! + 1;
  }

  const best = new Int32Array(count).fill(-1);
  const sums = new Float64Array(graph.meta.names.length);
  const touched: number[] = [];
  for (let net = 0; net < count; net++) {
    for (let i = groupStart[net]!; i < groupStart[net + 1]!; i++) {
      const b = grouped[i]!;
      const nameIndex = graph.name[b]!;
      if (nameIndex === NO_NAME) continue;
      if (sums[nameIndex] === 0) touched.push(nameIndex);
      sums[nameIndex] = sums[nameIndex]! + graph.lengthM[b]!;
    }
    let bestIndex = -1;
    let bestLength = -1;
    for (const nameIndex of touched) {
      const length = sums[nameIndex]!;
      if (length > bestLength || (length === bestLength && nameIndex < bestIndex)) {
        bestIndex = nameIndex;
        bestLength = length;
      }
      sums[nameIndex] = 0;
    }
    touched.length = 0;
    best[net] = bestIndex;
  }
  return best;
}
