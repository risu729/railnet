import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { resolve, sep } from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig, type Connect, type Plugin } from "vite";

// The pipeline writes its output (latest.json, graph/, tiles/) to the repository's
// dist/ (docs/web.md). When it holds a build, the dev and preview servers serve it at
// the site root, as the Worker does after deployment; otherwise the app shows the
// development sample from public/sample/.
const pipelineDist = resolve(import.meta.dirname, "../../dist");
const DATA_PATH = /^\/(?:latest\.json$|graph\/|tiles\/)/;

const contentType = (path: string): string =>
  path.endsWith(".pbf")
    ? "application/x-protobuf"
    : path.endsWith(".json")
      ? "application/json"
      : "application/octet-stream";

const servePipelineData: Connect.NextHandleFunction = (request, response, next) => {
  let path: string;
  try {
    path = decodeURIComponent((request.url ?? "").split("?")[0] ?? "");
  } catch {
    // A malformed escape such as "%E0%A4%A": not a data path.
    return next();
  }
  if (!DATA_PATH.test(path)) return next();
  const file = resolve(pipelineDist, `.${path}`);
  if (!file.startsWith(pipelineDist + sep)) return next();
  readFile(file).then(
    (body) => {
      response.setHeader("Content-Type", contentType(path));
      response.end(body);
    },
    () => {
      // Missing tiles must 404, as they do on the Worker.
      response.statusCode = 404;
      response.end();
    },
  );
};

const pipelineDataEnabled = () => existsSync(resolve(pipelineDist, "latest.json"));

function pipelineData(): Plugin {
  return {
    name: "railnet-pipeline-data",
    configureServer(server) {
      if (pipelineDataEnabled()) server.middlewares.use(servePipelineData);
    },
    configurePreviewServer(server) {
      if (pipelineDataEnabled()) server.middlewares.use(servePipelineData);
    },
  };
}

export default defineConfig({
  plugins: [react(), pipelineData()],
  worker: { format: "es" },
  build: {
    // maplibre-gl alone is about 1 MB minified; it gets its own chunk so that app
    // releases do not invalidate it in browser caches.
    chunkSizeWarningLimit: 1200,
    rolldownOptions: {
      output: {
        codeSplitting: { groups: [{ name: "maplibre", test: /node_modules[\\/]maplibre-gl/ }] },
      },
    },
  },
});
