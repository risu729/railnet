// Assembles the Worker's static assets in dist/: the Vite build plus the pipeline's
// output from the repository's dist/ (latest.json, graph/, tiles/), without the
// development sample or tippecanoe's metadata.json. Fails above the free plan's
// 20,000-file budget (ADR 0003).

import { cp, readdir, rm, stat } from "node:fs/promises";
import { resolve } from "node:path";

const FILE_BUDGET = 20_000;
const web = resolve(import.meta.dirname, "../dist");
const pipeline = resolve(import.meta.dirname, "../../../dist");

const exists = (path: string) =>
  stat(path).then(
    () => true,
    () => false,
  );

if (!(await exists(resolve(pipeline, "latest.json")))) {
  console.error(`No pipeline output: ${resolve(pipeline, "latest.json")} is missing.`);
  process.exit(1);
}
await rm(resolve(web, "sample"), { recursive: true, force: true });
for (const entry of ["latest.json", "graph", "tiles"]) {
  await cp(resolve(pipeline, entry), resolve(web, entry), { recursive: true });
}
// tippecanoe's metadata.json is not used by the app, and public/_headers would serve
// it as a protobuf like every other file under /tiles/.
for (const build of await readdir(resolve(web, "tiles"))) {
  await rm(resolve(web, "tiles", build, "metadata.json"), { force: true });
}

const files = (await readdir(web, { recursive: true, withFileTypes: true })).filter((entry) =>
  entry.isFile(),
);
console.log(`${files.length} asset files in ${web} (budget ${FILE_BUDGET})`);
if (files.length > FILE_BUDGET) {
  console.error("Over the Workers static asset file budget; lower the tiles' maximum zoom.");
  process.exit(1);
}
