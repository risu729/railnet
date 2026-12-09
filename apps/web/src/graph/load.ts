// Finds and downloads the current build: `latest.json`, then the graph of that build.
// Without `latest.json` (local development before the pipeline has run) the app falls
// back to the synthetic sample under `sample/` (scripts/make-sample.ts).

import { parseGraph, parseLatest, parseMeta, type Graph, type Latest } from "./format.ts";

export type TrackSource =
  /** Vector tiles from the pipeline: `tiles/<build_id>/{z}/{x}/{y}.pbf`. */
  | { kind: "tiles"; tilesUrl: string }
  /** The development sample as GeoJSON files: the tracks and the boundary points. */
  | { kind: "sample"; geojsonUrl: string; boundariesUrl: string };

export interface LoadedBuild {
  latest: Latest;
  graph: Graph;
  /** The raw graph.bin, for the worker's own copy. */
  bin: ArrayBuffer;
  source: TrackSource;
}

const resolve = (path: string): string => new URL(path, document.baseURI).href;

async function fetchOk(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, init);
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return response;
}

/** `latest.json`, or undefined when there is none (404, or a dev server's HTML page). */
export async function fetchLatest(): Promise<Latest | undefined> {
  // Revalidate every time: latest.json is the one file that changes in place.
  const response = await fetch(resolve("latest.json"), { cache: "no-cache" });
  if (response.status === 404) return undefined;
  if (!response.ok) throw new Error(`latest.json: HTTP ${response.status}`);
  if (!(response.headers.get("content-type") ?? "").includes("json")) return undefined;
  return parseLatest(await response.json());
}

async function fetchGraph(directory: string): Promise<{ graph: Graph; bin: ArrayBuffer }> {
  const [metaResponse, binResponse] = await Promise.all([
    fetchOk(resolve(`${directory}/graph.meta.json`)),
    fetchOk(resolve(`${directory}/graph.bin`)),
  ]);
  const meta = parseMeta(await metaResponse.json());
  const bin = await binResponse.arrayBuffer();
  return { graph: parseGraph(meta, bin), bin };
}

export async function loadBuild(): Promise<LoadedBuild> {
  const latest = await fetchLatest();
  if (latest) {
    const { graph, bin } = await fetchGraph(`graph/${latest.build_id}`);
    if (graph.meta.build_id !== latest.build_id) {
      throw new Error(
        `graph.meta.json build_id ${graph.meta.build_id} is not latest.json's ${latest.build_id}`,
      );
    }
    return {
      latest,
      graph,
      bin,
      // Append the template after resolving: URL() would percent-encode the braces.
      source: { kind: "tiles", tilesUrl: `${resolve(`tiles/${latest.build_id}/`)}{z}/{x}/{y}.pbf` },
    };
  }
  const { graph, bin } = await fetchGraph("sample");
  return {
    latest: { build_id: graph.meta.build_id, osm_timestamp: graph.meta.osm_timestamp },
    graph,
    bin,
    source: {
      kind: "sample",
      geojsonUrl: resolve("sample/tracks.geojson"),
      boundariesUrl: resolve("sample/boundaries.geojson"),
    },
  };
}

/** How often an open page looks for a newer build, and the least time between looks. */
const WATCH_INTERVAL_MS = 15 * 60_000;
const WATCH_MIN_GAP_MS = 60_000;

/**
 * Calls `onNewBuild` once when `latest.json` names a build other than `buildId`: every
 * 15 minutes, and when the page becomes visible again. Returns a function that stops
 * watching. Failed checks are ignored; the next one retries.
 */
export function watchLatest(buildId: string, onNewBuild: (buildId: string) => void): () => void {
  let stopped = false;
  let lastCheck = performance.now();
  const check = async () => {
    if (stopped || performance.now() - lastCheck < WATCH_MIN_GAP_MS) return;
    lastCheck = performance.now();
    try {
      const latest = await fetchLatest();
      if (!stopped && latest && latest.build_id !== buildId) {
        stop();
        onNewBuild(latest.build_id);
      }
    } catch {
      // Offline or a transient error: keep the current build.
    }
  };
  const onVisible = () => {
    if (document.visibilityState === "visible") void check();
  };
  const timer = setInterval(() => void check(), WATCH_INTERVAL_MS);
  document.addEventListener("visibilitychange", onVisible);
  function stop() {
    stopped = true;
    clearInterval(timer);
    document.removeEventListener("visibilitychange", onVisible);
  }
  return stop;
}
