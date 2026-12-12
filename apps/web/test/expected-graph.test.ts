// The pipeline's graph of its synthetic OSM fixture (docs/connectivity.md#graphbuild_idgraphbin):
// tests/fixtures/expected-graph/ holds graph.meta.json and graph.bin, and
// may hold partitions.json, the networks for each rule combination:
// { "<rules hash, e.g. per-01110-any-0>": [[block, ...], ...] } with each network's blocks in
// ascending order. Until the pipeline has written the fixture, the tests are skipped.

import { describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { parseGraph, parseMeta, type Graph } from "../src/graph/format.ts";
import { computeNetworks, popcount32, type NetworkResult } from "../src/networks/compute.ts";
import {
  GAUGE_MODES,
  POWER_MODES,
  decodeRulesHash,
  encodeRulesHash,
  type Rules,
} from "../src/networks/rules.ts";

const directory = resolve(import.meta.dirname, "../../../tests/fixtures/expected-graph");
const present = existsSync(resolve(directory, "graph.bin"));
const partitionsFile = resolve(directory, "partitions.json");
const hasPartitions = present && existsSync(partitionsFile);

if (!present) {
  console.warn(`Skipping the pipeline fixture tests: ${directory} does not exist yet.`);
} else if (!hasPartitions) {
  console.warn(`Skipping the partition comparison: ${partitionsFile} does not exist.`);
}

function loadGraph(): Graph {
  const meta = parseMeta(JSON.parse(readFileSync(resolve(directory, "graph.meta.json"), "utf8")));
  const bytes = readFileSync(resolve(directory, "graph.bin"));
  const bin = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  return parseGraph(meta, bin as ArrayBuffer);
}

/** Every rule combination: 2 gauge modes × 32 switch settings × 3 power modes × 2. */
const everyRules = (): Rules[] =>
  GAUGE_MODES.flatMap((mode) =>
    Array.from({ length: 32 }, (_, bits) => bits.toString(2).padStart(5, "0")).flatMap((switches) =>
      POWER_MODES.flatMap((power) =>
        ["0", "1"].map((linear) => decodeRulesHash(`${mode}-${switches}-${power}-${linear}`)!),
      ),
    ),
  );

/** The networks as sorted block lists, in a canonical order. */
function partition(result: NetworkResult, nblocks: number): number[][] {
  const networks = Array.from({ length: result.count }, (): number[] => []);
  for (let b = 0; b < nblocks; b++) {
    for (const net of [result.primary[b]!, result.secondary[b]!]) {
      if (net >= 0) networks[net]!.push(b);
    }
  }
  return networks.toSorted((x, y) => x[0]! - y[0]! || x.length - y.length);
}

describe.skipIf(!present)("the pipeline's fixture graph", () => {
  test("parses, and every rule combination gives consistent networks", () => {
    const graph = loadGraph();
    expect(graph.nblocks).toBeGreaterThan(0);
    for (const rules of everyRules()) {
      const result = computeNetworks(graph, rules);
      const counts = Array.from({ length: result.count }, () => 0);
      const lengths = Array.from({ length: result.count }, () => 0);
      for (let b = 0; b < graph.nblocks; b++) {
        const secondary = result.secondary[b]!;
        if (secondary >= 0) {
          // Only a multi-gauge block in "per" mode is in two networks.
          expect(rules.gaugeMode).toBe("per");
          expect(popcount32(graph.gauges[b]!)).toBeGreaterThan(1);
        }
        for (const net of [result.primary[b]!, secondary]) {
          if (net < 0) continue;
          counts[net]!++;
          lengths[net]! += graph.lengthM[b]!;
        }
      }
      expect(counts).toEqual([...result.blocks]);
      lengths.forEach((length, net) => expect(result.lengthM[net]!).toBeCloseTo(length, 0));
      for (let net = 1; net < result.count; net++) {
        expect(result.lengthM[net - 1]!).toBeGreaterThanOrEqual(result.lengthM[net]!);
      }
    }
  });

  test("splits linear-motor track and electrification as the pipeline's tests expect", () => {
    const graph = loadGraph();
    const block = (name: string): number => {
      const index = graph.meta.names.indexOf(name);
      const found = graph.name.indexOf(index);
      if (index < 0 || found < 0) throw new Error(`no block named ${name}`);
      return found;
    };
    const net = (rules: Partial<Rules>, name: string): number =>
      computeNetworks(graph, { ...decodeRulesHash("per-01110-any-0")!, ...rules }).primary[
        block(name)
      ]!;
    expect(net({}, "大江戸線")).toBe(net({}, "浅草線"));
    expect(net({ splitLinear: true }, "大江戸線")).not.toBe(net({ splitLinear: true }, "浅草線"));
    const lines = ["直流線", "第三軌条線", "交流線", "非電化線"];
    const groups = (powerMode: Rules["powerMode"]): number =>
      new Set(lines.map((name) => net({ powerMode }, name))).size;
    expect([groups("any"), groups("current"), groups("system")]).toEqual([1, 3, 4]);
  });

  test.skipIf(!hasPartitions)("matches partitions.json for every listed combination", () => {
    const graph = loadGraph();
    const expected = JSON.parse(readFileSync(partitionsFile, "utf8")) as Record<string, number[][]>;
    const keys = Object.keys(expected);
    expect(keys.length).toBeGreaterThan(0);
    for (const key of keys) {
      const rules = decodeRulesHash(key);
      if (!rules) throw new Error(`partitions.json key ${key} is not a rules hash`);
      const canonical = expected[key]!.map((blocks) => blocks.toSorted((x, y) => x - y)).toSorted(
        (x, y) => x[0]! - y[0]! || x.length - y.length,
      );
      expect({
        key: encodeRulesHash(rules),
        networks: partition(computeNetworks(graph, rules), graph.nblocks),
      }).toEqual({ key, networks: canonical });
    }
  });
});
