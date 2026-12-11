import { describe, expect, test } from "bun:test";
import { encodeGraph } from "../src/graph/encode.ts";
import {
  GraphFormatError,
  NO_NAME,
  graphByteLength,
  parseGraph,
  parseLatest,
  parseMeta,
} from "../src/graph/format.ts";
import { seikan } from "./seikan.ts";

const encoded = () => encodeGraph(seikan);

/** A parse of the Seikan graph after `edit` changed its bytes and `metaEdit` its meta. */
const corrupt = (edit: (view: DataView) => void, metaEdit: Record<string, unknown> = {}) => {
  const { meta, bin } = encoded();
  edit(new DataView(bin));
  return () => parseGraph({ ...meta, ...metaEdit }, bin);
};

describe("parseGraph", () => {
  test("reads back what the encoder wrote", () => {
    const { meta, bin } = encoded();
    const graph = parseGraph(meta, bin);
    expect(graph.nblocks).toBe(6);
    expect(graph.nlinks).toBe(5);
    expect([...graph.gauges]).toEqual([0b10, 0b10, 0b11, 0b01, 0b01, 0b01]);
    expect([...graph.lengthM]).toEqual([30_000, 40_000, 82_000, 30_000, 2_000, 38_000]);
    expect(meta.names[graph.name[2]!]).toBe("海峡線");
    expect([...graph.flags]).toEqual([0, 0, 0, 0, 1, 0]);
    expect([...graph.links]).toEqual([0, 2, 2, 1, 3, 4, 4, 2, 2, 5]);
  });

  test("lays out the arrays with padding to a multiple of four", () => {
    // 6 blocks: 16 + 96 + 96 + 18 = 226 bytes, padded to 228, then 5 links of 8 bytes.
    expect(graphByteLength(6, 5)).toBe(268);
    const { bin } = encoded();
    expect(bin.byteLength).toBe(268);
    expect(new TextDecoder().decode(bin.slice(0, 4))).toBe("SNRG");
    const view = new DataView(bin);
    expect(view.getUint32(4, true)).toBe(3);
    expect(view.getUint32(228, true)).toBe(0);
    expect(view.getUint32(232, true)).toBe(2);
  });

  test("aligns offsets beyond 2^31 bytes", () => {
    expect(graphByteLength(200_000_000, 0)).toBe(16 + 200_000_000 * 35);
    expect(graphByteLength(200_000_001, 0)).toBe(16 + 200_000_001 * 35 + 1);
  });

  test("marks unnamed blocks with 0xFFFFFFFF", () => {
    const { meta, bin } = encodeGraph({
      gauges: ["1067"],
      kinds: ["rail"],
      blocks: [{ gauges: ["1067"], lengthM: 1, kind: "rail" }],
      links: [],
    });
    expect(parseGraph(meta, bin).name[0]).toBe(NO_NAME);
  });

  test.each([
    ["bad magic", (v: DataView) => v.setUint8(0, 0x58), /magic/],
    ["bad version", (v: DataView) => v.setUint32(4, 1, true), /version/],
    ["block count differs from meta", (v: DataView) => v.setUint32(8, 7, true), /counts/],
    ["gauge bit outside meta.gauges", (v: DataView) => v.setUint32(16, 0b100, true), /gauge bit/],
    ["block without a gauge", (v: DataView) => v.setUint32(16, 0, true), /no gauge/],
    [
      "power bit outside meta.powers",
      (v: DataView) => v.setUint32(16 + 24, 0b10, true),
      /power bit/,
    ],
    [
      "block without a power key",
      (v: DataView) => v.setUint32(16 + 24, 0, true),
      /electrification/,
    ],
    ["name outside meta.names", (v: DataView) => v.setUint32(16 + 48, 99, true), /name index/],
    ["negative length", (v: DataView) => v.setFloat32(16 + 72, -1, true), /length/],
    ["infinite length", (v: DataView) => v.setFloat32(16 + 72, Infinity, true), /length/],
    ["NaN length", (v: DataView) => v.setFloat32(16 + 72, Number.NaN, true), /length/],
    [
      "bounding box west of its east",
      (v: DataView) => v.setFloat32(16 + 96, 180, true),
      /bounding box/,
    ],
    ["NaN bounding box", (v: DataView) => v.setFloat32(16 + 100, Number.NaN, true), /bounding box/],
    ["kind outside meta.kinds", (v: DataView) => v.setUint8(16 + 192, 1), /kind/],
    ["status that is not 0 or 1", (v: DataView) => v.setUint8(16 + 198, 2), /status/],
    ["unknown flags", (v: DataView) => v.setUint8(16 + 204, 16), /flags/],
    ["non-zero padding", (v: DataView) => v.setUint8(226, 1), /padding/],
    ["link outside the blocks", (v: DataView) => v.setUint32(228, 6, true), /outside the blocks/],
    ["link to itself", (v: DataView) => v.setUint32(232, 0, true), /itself/],
  ] as const)("rejects %s", (_label, edit, message) => {
    expect(corrupt(edit)).toThrow(message);
  });

  test("rejects a buffer of the wrong length", () => {
    const { meta, bin } = encoded();
    expect(() => parseGraph(meta, bin.slice(0, bin.byteLength - 4))).toThrow(GraphFormatError);
    expect(() => parseGraph(meta, new ArrayBuffer(8))).toThrow(/header/);
  });

  test("rejects counts that differ from graph.meta.json", () => {
    expect(corrupt(() => {}, { nlinks: 4 })).toThrow(/counts/);
  });
});

describe("parseMeta and parseLatest", () => {
  test("accept the published shapes", () => {
    const { meta } = encoded();
    expect(parseMeta(JSON.parse(JSON.stringify(meta)))).toEqual(meta);
    expect(
      parseLatest({ build_id: "20261209-abc", osm_timestamp: "2026-12-09T00:00:00Z" }),
    ).toEqual({
      build_id: "20261209-abc",
      osm_timestamp: "2026-12-09T00:00:00Z",
    });
  });

  test("reject other versions and malformed fields", () => {
    const { meta } = encoded();
    expect(() => parseMeta({ ...meta, version: 1 })).toThrow(/version/);
    expect(() => parseMeta({ ...meta, powers: undefined })).toThrow(/powers/);
    expect(() => parseMeta({ ...meta, powers: Array.from({ length: 33 }, String) })).toThrow(/32/);
    expect(() => parseMeta({ ...meta, names: [1] })).toThrow(/names/);
    expect(() => parseMeta({ ...meta, nblocks: -1 })).toThrow(/nblocks/);
    expect(() => parseMeta({ ...meta, gauges: Array.from({ length: 33 }, String) })).toThrow(/32/);
    for (const buildId of ["../x", "..", ".hidden", "a/b", ""]) {
      expect(() => parseLatest({ build_id: buildId, osm_timestamp: "" })).toThrow(/build_id/);
    }
    expect(parseLatest({ build_id: "20261208T120000Z-cb7dd6e9", osm_timestamp: "" }).build_id).toBe(
      "20261208T120000Z-cb7dd6e9",
    );
    expect(() => parseLatest(null)).toThrow(GraphFormatError);
  });
});
