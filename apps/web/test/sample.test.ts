import { expect, test } from "bun:test";
import { encodeGraph } from "../src/graph/encode.ts";
import { parseGraph } from "../src/graph/format.ts";
import { computeNetworks, popcount32 } from "../src/networks/compute.ts";
import { DEFAULT_RULES } from "../src/networks/rules.ts";
import { SAMPLE_BLOCKS, sampleGeoJson, sampleGraph } from "../scripts/sample-graph.ts";

const { meta, bin } = encodeGraph(sampleGraph());
const graph = parseGraph(meta, bin);
const count = (rules = {}) => computeNetworks(graph, { ...DEFAULT_RULES, ...rules }).count;

test("the development sample shows the Seikan rules", () => {
  // Shinkansen, conventional 1067 mm, Hakodate tram; the suspended block is excluded.
  expect(count()).toBe(3);
  expect(count({ includeFreight: false })).toBe(4);
  expect(count({ gaugeMode: "dual" })).toBe(2);
  expect(count({ gaugeMode: "any" })).toBe(2);
  expect(count({ includeTram: false })).toBe(2);
});

test("every sample block has one GeoJSON feature with the tile properties", () => {
  const geojson = sampleGeoJson();
  expect(geojson.features.map((feature) => feature.properties.block)).toEqual(
    SAMPLE_BLOCKS.map((_, i) => i),
  );
  for (const feature of geojson.features) {
    const b = feature.properties.block;
    expect(feature.properties.kind).toBe(meta.kinds[graph.kind[b]!]!);
    expect(feature.properties.status).toBe(graph.status[b]!);
    expect(feature.properties.flags).toBe(graph.flags[b]!);
    expect(feature.properties.multi_gauge).toBe(popcount32(graph.gauges[b]!) > 1 ? 1 : 0);
    expect(feature.properties.name).toBe(meta.names[graph.name[b]!]!);
  }
});
