// Writes the development sample to public/sample/ (git-ignored): graph.meta.json,
// graph.bin, tracks.geojson and boundaries.geojson. `mise run //apps/web:sample` runs it, and the dev and
// build tasks depend on that.

import { mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { encodeGraph } from "../src/graph/encode.ts";
import { sampleBoundaries, sampleGeoJson, sampleGraph } from "./sample-graph.ts";

const directory = resolve(import.meta.dirname, "../public/sample");
const { meta, bin } = encodeGraph(sampleGraph());

await mkdir(directory, { recursive: true });
await writeFile(resolve(directory, "graph.meta.json"), `${JSON.stringify(meta, null, 2)}\n`);
await writeFile(resolve(directory, "graph.bin"), new Uint8Array(bin));
await writeFile(resolve(directory, "tracks.geojson"), `${JSON.stringify(sampleGeoJson())}\n`);
await writeFile(
  resolve(directory, "boundaries.geojson"),
  `${JSON.stringify(sampleBoundaries())}\n`,
);
console.log(`Wrote ${meta.nblocks} blocks and ${meta.nlinks} links to ${directory}`);
