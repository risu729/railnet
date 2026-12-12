// Reader for the graph files the pipeline publishes (docs/connectivity.md#公開するファイル).
// The reader rejects anything that does not match the format exactly, so a
// pipeline bug shows up as a load error instead of wrong networks.

export const GRAPH_MAGIC = "SNRG";
export const GRAPH_VERSION = 3;
export const HEADER_BYTES = 16;
/** `name[i]` value for a block without a name. */
export const NO_NAME = 0xff_ff_ff_ff;

export const FLAG_FREIGHT_ONLY = 1;
export const FLAG_SIDING = 2;
export const FLAG_LINEAR_MOTOR = 4;
export const FLAG_ISOLATED = 8;
const KNOWN_FLAGS = FLAG_FREIGHT_ONLY | FLAG_SIDING | FLAG_LINEAR_MOTOR | FLAG_ISOLATED;

/** The current of an electrification key in `meta.powers`: dc, ac, none or unknown. */
export const powerCurrent = (key: string): string => key.split(":", 1)[0]!;

export const STATUS_ACTIVE = 0;
export const STATUS_SUSPENDED = 1;

/** `latest.json`: points the app at the current build. */
export interface Latest {
  build_id: string;
  osm_timestamp: string;
}

/** `graph/<build_id>/graph.meta.json`. */
export interface GraphMeta {
  version: number;
  build_id: string;
  osm_timestamp: string;
  gauges: string[];
  /** Electrification keys, such as `dc:1500:contact_line` (docs/connectivity.md). */
  powers: string[];
  kinds: string[];
  names: string[];
  nblocks: number;
  nlinks: number;
}

/** The parsed `graph.bin` arrays. Block indices run from 0 to nblocks - 1. */
export interface Graph {
  meta: GraphMeta;
  nblocks: number;
  nlinks: number;
  /** Bit i set = `meta.gauges[i]`. */
  gauges: Uint32Array;
  /** Bit i set = `meta.powers[i]`. */
  power: Uint32Array;
  /** Index into `meta.names`, or `NO_NAME`. */
  name: Uint32Array;
  lengthM: Float32Array;
  /** Per block west, south, east, north in degrees (4 values per block). */
  bbox: Float32Array;
  /** Index into `meta.kinds`. */
  kind: Uint8Array;
  status: Uint8Array;
  flags: Uint8Array;
  /** Block index pairs: links[2i] and links[2i + 1]. */
  links: Uint32Array;
}

export class GraphFormatError extends Error {
  override name = "GraphFormatError";
}

function fail(message: string): never {
  throw new GraphFormatError(message);
}

const isStringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");

const isCount = (value: unknown): value is number =>
  typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 0xff_ff_ff_ff;

/** Checks the shape of `latest.json`. */
export function parseLatest(value: unknown): Latest {
  if (typeof value !== "object" || value === null) {
    fail("latest.json is not an object");
  }
  const { build_id: buildId, osm_timestamp: osmTimestamp } = value as Record<string, unknown>;
  // A path segment: word characters, dots and hyphens, never starting with a dot.
  if (typeof buildId !== "string" || !/^[\w-][\w.-]*$/.test(buildId)) {
    fail("latest.json has no valid build_id");
  }
  if (typeof osmTimestamp !== "string") {
    fail("latest.json has no osm_timestamp");
  }
  return { build_id: buildId, osm_timestamp: osmTimestamp };
}

/** Checks the shape of `graph.meta.json`. */
export function parseMeta(value: unknown): GraphMeta {
  if (typeof value !== "object" || value === null) {
    fail("graph.meta.json is not an object");
  }
  const meta = value as Record<string, unknown>;
  if (meta["version"] !== GRAPH_VERSION) {
    fail(`graph.meta.json version ${String(meta["version"])} is not ${GRAPH_VERSION}`);
  }
  for (const key of ["build_id", "osm_timestamp"]) {
    if (typeof meta[key] !== "string") {
      fail(`graph.meta.json ${key} is not a string`);
    }
  }
  for (const key of ["gauges", "powers", "kinds", "names"]) {
    if (!isStringArray(meta[key])) {
      fail(`graph.meta.json ${key} is not a list of strings`);
    }
  }
  for (const key of ["nblocks", "nlinks"]) {
    if (!isCount(meta[key])) {
      fail(`graph.meta.json ${key} is not a count`);
    }
  }
  const parsed = meta as unknown as GraphMeta;
  if (parsed.gauges.length > 32) {
    fail(`graph.meta.json lists ${parsed.gauges.length} gauges; the bitmask holds 32`);
  }
  if (parsed.powers.length > 32) {
    fail(
      `graph.meta.json lists ${parsed.powers.length} electrification keys; the bitmask holds 32`,
    );
  }
  if (parsed.kinds.length > 256) {
    fail(`graph.meta.json lists ${parsed.kinds.length} kinds; a u8 holds 256`);
  }
  return parsed;
}

/** Byte length of `graph.bin` for the given counts. */
export function graphByteLength(nblocks: number, nlinks: number): number {
  const attributes = HEADER_BYTES + nblocks * 32 + nblocks * 3;
  return align4(attributes) + nlinks * 8;
}

// Arithmetic, not bitwise: `& ~3` would wrap byte offsets at 2^31.
export const align4 = (n: number): number => Math.ceil(n / 4) * 4;

const hostIsLittleEndian = new Uint8Array(new Uint32Array([1]).buffer)[0] === 1;

function u32Array(view: DataView, offset: number, count: number): Uint32Array {
  if (hostIsLittleEndian) {
    return new Uint32Array(view.buffer, view.byteOffset + offset, count);
  }
  const out = new Uint32Array(count);
  for (let i = 0; i < count; i++) out[i] = view.getUint32(offset + i * 4, true);
  return out;
}

function f32Array(view: DataView, offset: number, count: number): Float32Array {
  if (hostIsLittleEndian) {
    return new Float32Array(view.buffer, view.byteOffset + offset, count);
  }
  const out = new Float32Array(count);
  for (let i = 0; i < count; i++) out[i] = view.getFloat32(offset + i * 4, true);
  return out;
}

/** The mask with the low `count` bits set, for `count` from 0 to 32. */
const fullMask = (count: number): number => (count === 32 ? 0xff_ff_ff_ff : (1 << count) - 1);

/**
 * Parses `graph.bin` against its `graph.meta.json`. The typed arrays are views into
 * `buffer` (on little-endian hosts), so the buffer must not be transferred afterwards.
 */
export function parseGraph(meta: GraphMeta, buffer: ArrayBuffer): Graph {
  if (buffer.byteLength < HEADER_BYTES) {
    fail(`graph.bin is ${buffer.byteLength} bytes, shorter than its header`);
  }
  const view = new DataView(buffer);
  const magic = String.fromCharCode(
    view.getUint8(0),
    view.getUint8(1),
    view.getUint8(2),
    view.getUint8(3),
  );
  if (magic !== GRAPH_MAGIC) {
    fail(`graph.bin magic is ${JSON.stringify(magic)}, not ${GRAPH_MAGIC}`);
  }
  const version = view.getUint32(4, true);
  if (version !== GRAPH_VERSION) {
    fail(`graph.bin version ${version} is not ${GRAPH_VERSION}`);
  }
  const nblocks = view.getUint32(8, true);
  const nlinks = view.getUint32(12, true);
  if (nblocks !== meta.nblocks || nlinks !== meta.nlinks) {
    fail(
      `graph.bin counts (${nblocks} blocks, ${nlinks} links) differ from graph.meta.json ` +
        `(${meta.nblocks}, ${meta.nlinks})`,
    );
  }
  const expected = graphByteLength(nblocks, nlinks);
  if (buffer.byteLength !== expected) {
    fail(`graph.bin is ${buffer.byteLength} bytes; the counts need ${expected}`);
  }

  let offset = HEADER_BYTES;
  const gauges = u32Array(view, offset, nblocks);
  offset += nblocks * 4;
  const power = u32Array(view, offset, nblocks);
  offset += nblocks * 4;
  const name = u32Array(view, offset, nblocks);
  offset += nblocks * 4;
  const lengthM = f32Array(view, offset, nblocks);
  offset += nblocks * 4;
  const bbox = f32Array(view, offset, nblocks * 4);
  offset += nblocks * 16;
  const kind = new Uint8Array(buffer, offset, nblocks);
  offset += nblocks;
  const status = new Uint8Array(buffer, offset, nblocks);
  offset += nblocks;
  const flags = new Uint8Array(buffer, offset, nblocks);
  offset += nblocks;
  for (let pad = offset; pad < align4(offset); pad++) {
    if (view.getUint8(pad) !== 0) fail(`graph.bin padding byte ${pad} is not zero`);
  }
  offset = align4(offset);
  const links = u32Array(view, offset, nlinks * 2);

  const gaugeMask = fullMask(meta.gauges.length);
  const powerMask = fullMask(meta.powers.length);
  for (let b = 0; b < nblocks; b++) {
    if ((gauges[b]! & ~gaugeMask) !== 0) fail(`block ${b} has a gauge bit outside meta.gauges`);
    if (gauges[b] === 0) fail(`block ${b} has no gauge`);
    if ((power[b]! & ~powerMask) !== 0) fail(`block ${b} has a power bit outside meta.powers`);
    if (power[b] === 0) fail(`block ${b} has no electrification key`);
    const nameIndex = name[b]!;
    if (nameIndex !== NO_NAME && nameIndex >= meta.names.length) {
      fail(`block ${b} name index ${nameIndex} is outside meta.names`);
    }
    if (kind[b]! >= meta.kinds.length) fail(`block ${b} kind ${kind[b]} is outside meta.kinds`);
    if (status[b]! > STATUS_SUSPENDED) fail(`block ${b} status ${status[b]} is not 0 or 1`);
    if ((flags[b]! & ~KNOWN_FLAGS) !== 0) fail(`block ${b} has unknown flags ${flags[b]}`);
    const length = lengthM[b]!;
    if (!Number.isFinite(length) || length < 0) fail(`block ${b} length ${length} is not a length`);
    const west = bbox[4 * b]!;
    const south = bbox[4 * b + 1]!;
    const east = bbox[4 * b + 2]!;
    const north = bbox[4 * b + 3]!;
    if (!(
      west >= -180 &&
      east <= 180 &&
      west <= east &&
      south >= -90 &&
      north <= 90 &&
      south <= north
    )) {
      fail(`block ${b} bounding box ${west} ${south} ${east} ${north} is not a box`);
    }
  }
  for (let i = 0; i < nlinks; i++) {
    const a = links[2 * i]!;
    const b = links[2 * i + 1]!;
    if (a >= nblocks || b >= nblocks) fail(`link ${i} (${a}, ${b}) points outside the blocks`);
    if (a === b) fail(`link ${i} joins block ${a} to itself`);
  }

  return { meta, nblocks, nlinks, gauges, power, name, lengthM, bbox, kind, status, flags, links };
}
