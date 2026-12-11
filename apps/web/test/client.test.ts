import { expect, test } from "bun:test";
import { encodeGraph } from "../src/graph/encode.ts";
import { parseGraph } from "../src/graph/format.ts";
import { NetworkClient, type WorkerLike } from "../src/networks/client.ts";
import { computeNetworks } from "../src/networks/compute.ts";
import type { WorkerRequest } from "../src/networks/protocol.ts";
import { DEFAULT_RULES } from "../src/networks/rules.ts";
import { seikan } from "./seikan.ts";

/** A stand-in worker that answers in-process, and can be made to crash. */
class FakeWorker implements WorkerLike {
  private readonly listeners = new Map<string, (event: never) => void>();
  terminated = false;
  /** Compute requests are held until `answer` or `crash`. */
  held: WorkerRequest[] = [];
  private graph: ReturnType<typeof parseGraph> | undefined;

  /** Keeps one listener per event type, which is all the client registers. */
  addEventListener(type: string, listener: (event: never) => void): void {
    this.listeners.set(type, listener);
  }

  /** Dispatches `event` to the listener for `type`, as the worker would. */
  emit(type: string, event: object): void {
    this.listeners.get(type)?.(event as never);
  }

  postMessage(message: WorkerRequest): void {
    if (message.type === "init") {
      this.graph = parseGraph(message.meta, message.bin);
      queueMicrotask(() => this.reply({ type: "ready" }));
    } else {
      this.held.push(message);
    }
  }

  answer(): void {
    for (const request of this.held.splice(0)) {
      if (request.type !== "compute") continue;
      const result = computeNetworks(this.graph!, request.rules);
      this.reply({ type: "result", id: request.id, result, elapsedMs: 1 });
    }
  }

  crash(message: string): void {
    this.emit("error", { message, preventDefault() {} });
  }

  terminate(): void {
    this.terminated = true;
  }

  private reply(data: unknown): void {
    this.emit("message", { data });
  }
}

const start = () => {
  const { meta, bin } = encodeGraph(seikan);
  const worker = new FakeWorker();
  return { worker, client: new NetworkClient(meta, bin, () => worker) };
};

test("delivers only the answer to the latest request", async () => {
  const { worker, client } = start();
  const first = client.compute(DEFAULT_RULES);
  const second = client.compute({ ...DEFAULT_RULES, gaugeMode: "dual" });
  await Bun.sleep(0);
  worker.answer();
  expect(await first).toBeUndefined();
  expect((await second)?.result.count).toBe(1);
});

test("rejects waiting and later requests when the worker crashes after start-up", async () => {
  const { worker, client } = start();
  const waiting = client.compute(DEFAULT_RULES);
  await Bun.sleep(0);
  expect(worker.held).toHaveLength(1);
  worker.crash("out of memory");
  await expect(waiting).rejects.toThrow("out of memory");
  expect(worker.terminated).toBe(true);
  await expect(client.compute(DEFAULT_RULES)).rejects.toThrow("out of memory");
});

test("rejects when a message from the worker cannot be read", async () => {
  const { worker, client } = start();
  const waiting = client.compute(DEFAULT_RULES);
  await Bun.sleep(0);
  worker.emit("messageerror", {});
  await expect(waiting).rejects.toThrow(/unreadable/);
});

test("rejects requests when the worker fails before it is ready", async () => {
  const { meta, bin } = encodeGraph(seikan);
  const worker = new FakeWorker();
  worker.postMessage = () => {};
  const client = new NetworkClient(meta, bin, () => worker);
  worker.crash("could not start");
  await expect(client.compute(DEFAULT_RULES)).rejects.toThrow("could not start");
});
