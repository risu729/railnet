// Writer for graph.bin, the inverse of parseGraph. The app never writes graphs; the
// tests, the benchmark and the development sample (scripts/) use this to build them.

import {
  GRAPH_MAGIC,
  GRAPH_VERSION,
  HEADER_BYTES,
  NO_NAME,
  align4,
  graphByteLength,
  type GraphMeta,
} from "./format.ts";

export interface BlockInput {
  /** Gauge keys from `gauges`, for example ["1067", "1435"]. */
  gauges: readonly string[];
  /** Electrification keys from `powers`; defaults to the first key. */
  powers?: readonly string[];
  name?: string | undefined;
  lengthM: number;
  /** West, south, east, north in degrees; defaults to a point at 139.7, 35.7. */
  bbox?: readonly [number, number, number, number];
  kind: string;
  status?: number;
  flags?: number;
}

export interface GraphInput {
  buildId?: string;
  osmTimestamp?: string;
  gauges: readonly string[];
  /** Electrification keys; defaults to ["unknown"]. */
  powers?: readonly string[];
  kinds: readonly string[];
  blocks: readonly BlockInput[];
  links: readonly (readonly [number, number])[];
}

export interface EncodedGraph {
  meta: GraphMeta;
  bin: ArrayBuffer;
}

export function encodeGraph(input: GraphInput): EncodedGraph {
  const names: string[] = [];
  const nameIndex = new Map<string, number>();
  for (const block of input.blocks) {
    if (block.name !== undefined && !nameIndex.has(block.name)) {
      nameIndex.set(block.name, names.length);
      names.push(block.name);
    }
  }
  const meta: GraphMeta = {
    version: GRAPH_VERSION,
    build_id: input.buildId ?? "test",
    osm_timestamp: input.osmTimestamp ?? "2026-12-09T00:00:00Z",
    gauges: [...input.gauges],
    powers: [...(input.powers ?? ["unknown"])],
    kinds: [...input.kinds],
    names,
    nblocks: input.blocks.length,
    nlinks: input.links.length,
  };
  return { meta, bin: encodeArrays(meta, input, nameIndex) };
}

function encodeArrays(
  meta: GraphMeta,
  input: GraphInput,
  nameIndex: ReadonlyMap<string, number>,
): ArrayBuffer {
  const { nblocks, nlinks } = meta;
  const bin = new ArrayBuffer(graphByteLength(nblocks, nlinks));
  const view = new DataView(bin);
  for (let i = 0; i < 4; i++) view.setUint8(i, GRAPH_MAGIC.charCodeAt(i));
  view.setUint32(4, GRAPH_VERSION, true);
  view.setUint32(8, nblocks, true);
  view.setUint32(12, nlinks, true);

  const gaugesAt = HEADER_BYTES;
  const powerAt = gaugesAt + nblocks * 4;
  const nameAt = powerAt + nblocks * 4;
  const lengthAt = nameAt + nblocks * 4;
  const bboxAt = lengthAt + nblocks * 4;
  const kindAt = bboxAt + nblocks * 16;
  const statusAt = kindAt + nblocks;
  const flagsAt = statusAt + nblocks;
  const linksAt = align4(flagsAt + nblocks);

  const maskOf = (keys: readonly string[], all: readonly string[], what: string): number => {
    let mask = 0;
    for (const key of keys) {
      const bit = all.indexOf(key);
      if (bit < 0) throw new Error(`${what} ${key} is not in ${what}s`);
      mask |= 1 << bit;
    }
    return mask >>> 0;
  };
  input.blocks.forEach((block, b) => {
    const mask = maskOf(block.gauges, meta.gauges, "gauge");
    const power = maskOf(block.powers ?? [meta.powers[0]!], meta.powers, "power");
    const kind = meta.kinds.indexOf(block.kind);
    if (kind < 0) throw new Error(`kind ${block.kind} is not in kinds`);
    view.setUint32(gaugesAt + b * 4, mask, true);
    view.setUint32(powerAt + b * 4, power, true);
    view.setUint32(
      nameAt + b * 4,
      block.name === undefined ? NO_NAME : (nameIndex.get(block.name) ?? NO_NAME),
      true,
    );
    view.setFloat32(lengthAt + b * 4, block.lengthM, true);
    (block.bbox ?? [139.7, 35.7, 139.7, 35.7]).forEach((value, i) => {
      view.setFloat32(bboxAt + b * 16 + i * 4, value, true);
    });
    view.setUint8(kindAt + b, kind);
    view.setUint8(statusAt + b, block.status ?? 0);
    view.setUint8(flagsAt + b, block.flags ?? 0);
  });
  input.links.forEach(([a, b], i) => {
    view.setUint32(linksAt + i * 8, a, true);
    view.setUint32(linksAt + i * 8 + 4, b, true);
  });
  return bin;
}
