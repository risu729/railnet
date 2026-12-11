// Main-thread side of the network worker: one request at a time per caller, and only
// the answer to the latest request is delivered. If the worker fails (an error at
// start-up, a crash, or a message it cannot read), every waiting and later request is
// rejected with that error.

import type { GraphMeta } from "../graph/format.ts";
import type { NetworkResult } from "./compute.ts";
import type { WorkerRequest, WorkerResponse } from "./protocol.ts";
import type { Rules } from "./rules.ts";

export interface Computed {
  result: NetworkResult;
  elapsedMs: number;
}

/** The parts of a Worker that the client uses, so that tests can stand in for it. */
export interface WorkerLike {
  addEventListener(type: "message", listener: (event: MessageEvent<WorkerResponse>) => void): void;
  addEventListener(type: "error", listener: (event: ErrorEvent) => void): void;
  addEventListener(type: "messageerror", listener: (event: MessageEvent) => void): void;
  postMessage(message: WorkerRequest, transfer: Transferable[]): void;
  terminate(): void;
}

const startWorker = (): WorkerLike =>
  new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }) as WorkerLike;

export class NetworkClient {
  private readonly worker: WorkerLike;
  private latest = 0;
  private readonly pending = new Map<
    number,
    { resolve: (value: Computed | undefined) => void; reject: (error: Error) => void }
  >();
  private readonly ready: Promise<void>;
  private rejectReady: (error: Error) => void = () => {};
  private failure: Error | undefined;

  /** Sends a copy of `bin` to the worker; the caller keeps its own buffer. */
  constructor(meta: GraphMeta, bin: ArrayBuffer, createWorker: () => WorkerLike = startWorker) {
    this.worker = createWorker();
    this.ready = new Promise((resolve, reject) => {
      this.rejectReady = reject;
      this.worker.addEventListener("message", (event) => {
        const message = event.data;
        if (message.type === "ready") resolve();
        else if (message.type === "error" && message.id === null) this.fail(message.message);
        else this.settle(message);
      });
    });
    // A rejection nobody awaits yet is not an unhandled one; compute() reports it.
    this.ready.catch(() => {});
    this.worker.addEventListener("error", (event) => {
      event.preventDefault();
      this.fail(event.message || "the network worker stopped");
    });
    this.worker.addEventListener("messageerror", () =>
      this.fail("a message from the network worker was unreadable"),
    );
    const copy = bin.slice(0);
    this.worker.postMessage({ type: "init", meta, bin: copy }, [copy]);
  }

  /** Resolves with the result, or undefined when a newer request superseded this one. */
  async compute(rules: Rules): Promise<Computed | undefined> {
    await this.ready;
    if (this.failure) throw this.failure;
    const id = ++this.latest;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ type: "compute", id, rules }, []);
    });
  }

  terminate(): void {
    this.worker.terminate();
    for (const { resolve } of this.pending.values()) resolve(undefined);
    this.pending.clear();
  }

  private fail(message: string): void {
    this.failure ??= new Error(message);
    this.rejectReady(this.failure);
    for (const { reject } of this.pending.values()) reject(this.failure);
    this.pending.clear();
    this.worker.terminate();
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
