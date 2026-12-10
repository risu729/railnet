// Messages between the app and the network worker (worker.ts, client.ts).

import type { GraphMeta } from "../graph/format.ts";
import type { NetworkResult } from "./compute.ts";
import type { Rules } from "./rules.ts";

export type WorkerRequest =
  /** The worker parses its own copy of graph.bin; `bin` is transferred. */
  | { type: "init"; meta: GraphMeta; bin: ArrayBuffer }
  | { type: "compute"; id: number; rules: Rules };

export type WorkerResponse =
  | { type: "ready" }
  | { type: "result"; id: number; result: NetworkResult; elapsedMs: number }
  | { type: "error"; id: number | null; message: string };

/** The buffers of a result, for postMessage transfer. */
export const resultTransfer = (result: NetworkResult): ArrayBuffer[] =>
  [
    result.primary,
    result.secondary,
    result.lengthM,
    result.name,
    result.gauges,
    result.blocks,
    result.color,
  ].map((array) => array.buffer as ArrayBuffer);
