// Main-thread side of the network worker: one request at a time per caller, and only
// the answer to the latest request is delivered.

import type { GraphMeta } from "../graph/format.ts";
import type { NetworkResult } from "./compute.ts";
import type { WorkerRequest, WorkerResponse } from "./protocol.ts";
import type { Rules } from "./rules.ts";

export interface Computed {
  result: NetworkResult;
  elapsedMs: number;
}

export class NetworkClient {
  private readonly worker: Worker;
  private latest = 0;
  private readonly pending = new Map<
    number,
    { resolve: (value: Computed | undefined) => void; reject: (error: Error) => void }
  >();
  private readonly ready: Promise<void>;

  /** Sends a copy of `bin` to the worker; the caller keeps its own buffer. */
  constructor(meta: GraphMeta, bin: ArrayBuffer) {
    this.worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
    this.ready = new Promise((resolve, reject) => {
      this.worker.onmessage = (event: MessageEvent<WorkerResponse>) => {
        const message = event.data;
        if (message.type === "ready") {
          resolve();
        } else if (message.type === "error" && message.id === null) {
          reject(new Error(message.message));
        } else {
          this.settle(message);
        }
      };
      this.worker.onerror = (event) => reject(new Error(event.message));
    });
    const copy = bin.slice(0);
    this.post({ type: "init", meta, bin: copy }, [copy]);
  }

  /** Resolves with the result, or undefined when a newer request superseded this one. */
  async compute(rules: Rules): Promise<Computed | undefined> {
    await this.ready;
    const id = ++this.latest;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.post({ type: "compute", id, rules });
    });
  }

  terminate(): void {
    this.worker.terminate();
    for (const { resolve } of this.pending.values()) resolve(undefined);
    this.pending.clear();
  }

  private post(request: WorkerRequest, transfer: Transferable[] = []): void {
    this.worker.postMessage(request, transfer);
  }

  private settle(message: Exclude<WorkerResponse, { type: "ready" }>): void {
    if (message.id === null) return;
    const waiter = this.pending.get(message.id);
    this.pending.delete(message.id);
    if (!waiter) return;
    if (message.type === "error") {
      waiter.reject(new Error(message.message));
    } else if (message.id !== this.latest) {
      waiter.resolve(undefined);
    } else {
      waiter.resolve({ result: message.result, elapsedMs: message.elapsedMs });
    }
  }
}
