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
  name?: string | undefined;
  lengthM: number;
  kind: string;
  status?: number;
  flags?: number;
}

export interface GraphInput {
  buildId?: string;
  osmTimestamp?: string;
  gauges: readonly string[];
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
  const nameAt = gaugesAt + nblocks * 4;
  const lengthAt = nameAt + nblocks * 4;
  const kindAt = lengthAt + nblocks * 4;
  const statusAt = kindAt + nblocks;
  const flagsAt = statusAt + nblocks;
  const linksAt = align4(flagsAt + nblocks);

  input.blocks.forEach((block, b) => {
    let mask = 0;
    for (const gauge of block.gauges) {
      const bit = meta.gauges.indexOf(gauge);
      if (bit < 0) throw new Error(`gauge ${gauge} is not in gauges`);
      mask |= 1 << bit;
    }
    const kind = meta.kinds.indexOf(block.kind);
    if (kind < 0) throw new Error(`kind ${block.kind} is not in kinds`);
    view.setUint32(gaugesAt + b * 4, mask >>> 0, true);
    view.setUint32(
      nameAt + b * 4,
      block.name === undefined ? NO_NAME : (nameIndex.get(block.name) ?? NO_NAME),
      true,
    );
    view.setFloat32(lengthAt + b * 4, block.lengthM, true);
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
