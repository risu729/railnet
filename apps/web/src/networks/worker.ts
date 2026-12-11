// Web Worker that owns a copy of the graph and computes networks on request.

import { parseGraph, type Graph } from "../graph/format.ts";
import { computeNetworks } from "./compute.ts";
import { resultTransfer, type WorkerRequest, type WorkerResponse } from "./protocol.ts";

interface WorkerScope {
  addEventListener(type: "message", listener: (event: MessageEvent<WorkerRequest>) => void): void;
  postMessage(message: WorkerResponse, transfer?: Transferable[]): void;
}

const scope = globalThis as unknown as WorkerScope;
let graph: Graph | undefined;

scope.addEventListener("message", (event) => {
  const request = event.data;
  try {
    if (request.type === "init") {
      graph = parseGraph(request.meta, request.bin);
      scope.postMessage({ type: "ready" });
      return;
    }
    if (!graph) throw new Error("the worker has no graph yet");
    const started = performance.now();
    const result = computeNetworks(graph, request.rules);
    const elapsedMs = performance.now() - started;
    scope.postMessage(
      { type: "result", id: request.id, result, elapsedMs },
      resultTransfer(result),
    );
  } catch (error) {
    scope.postMessage({
      type: "error",
      id: request.type === "compute" ? request.id : null,
      message: error instanceof Error ? error.message : String(error),
    });
  }
});
