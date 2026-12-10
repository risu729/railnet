// Browser benchmark of the map (not part of CI): `mise run //apps/web:bench-browser`.
// Builds the app in `--mode bench`, serves it with a random graph of Japan's size as the
// development sample (one GeoJSON feature per block), opens it in headless Chrome and
// times rule and selection changes from the input event until the map is idle again.
//
// Chrome comes from the system: CHROME_PATH, else Playwright's "chrome" channel. The
// basemap is blocked, so only the tracks are drawn. The pages carry the headers of
// public/_headers for `/*`, so a Content-Security-Policy violation shows up here.

import { readFileSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve as resolvePath } from "node:path";
import { chromium, type Page } from "playwright-core";
import { build, preview, type Plugin } from "vite";
import { encodeGraph } from "../src/graph/encode.ts";
import { INCLUDE_LABEL } from "../src/ui/labels.ts";
import { randomGraph } from "./random-graph.ts";

const nblocks = Number(process.argv[2] ?? 200_000);
const nlinks = Number(process.argv[3] ?? 300_000);
const rounds = Number(process.env["BENCH_ROUNDS"] ?? 3);
const root = resolvePath(import.meta.dirname, "..");

// The graph, and a GeoJSON line per block on a grid over Japan.
const columns = Math.ceil(Math.sqrt(nblocks * 1.2));
const rows = Math.ceil(nblocks / columns);
const [west, south, east, north] = [129, 31, 145.5, 45];
const dx = (east - west) / columns;
const dy = (north - south) / rows;
const random = randomGraph(nblocks, nlinks);
// Each block's box is the cell its line is drawn in.
const input = {
  ...random,
  blocks: random.blocks.map((block, b) => {
    const x = west + (b % columns) * dx;
    const y = south + Math.floor(b / columns) * dy;
    return { ...block, bbox: [x, y, x + dx * 0.9, y + dy * 0.9] as const };
  }),
};
const { meta, bin } = encodeGraph({ ...input, buildId: "bench" });
const toFixed5 = (degrees: number) => Math.round(degrees * 1e5) / 1e5;
const geojson = JSON.stringify({
  type: "FeatureCollection",
  features: input.blocks.map((block, b) => {
    const x = west + (b % columns) * dx;
    const y = south + Math.floor(b / columns) * dy;
    const point = (lng: number, lat: number) => [toFixed5(lng), toFixed5(lat)];
    return {
      type: "Feature",
      properties: {
        block: b,
        kind: block.kind,
        status: block.status ?? 0,
        flags: block.flags ?? 0,
        multi_gauge: block.gauges.length > 1 ? 1 : 0,
        ...(block.name === undefined ? {} : { name: block.name }),
      },
      geometry: {
        type: "LineString",
        coordinates: [
          point(x, y),
          point(x + dx * 0.9, y + dy * 0.45),
          point(x + dx * 0.9, y + dy * 0.9),
        ],
      },
    };
  }),
});

/** The `/*` block of public/_headers. */
function siteHeaders(): [string, string][] {
  const text = readFileSync(resolvePath(root, "public/_headers"), "utf8");
  const block = /^\/\*\n((?:[ \t]+.*\n)+)/m.exec(text)?.[1] ?? "";
  return block
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const colon = line.indexOf(":");
      return [line.slice(0, colon).trim(), line.slice(colon + 1).trim()];
    });
}

const sample: Record<string, [string, string | Uint8Array]> = {
  "/sample/graph.meta.json": ["application/json", JSON.stringify(meta)],
  "/sample/graph.bin": ["application/octet-stream", new Uint8Array(bin)],
  "/sample/tracks.geojson": ["application/geo+json", geojson],
  // The bench graph has no boundary points; this keeps the request off public/sample/.
  "/sample/boundaries.geojson": [
    "application/geo+json",
    JSON.stringify({ type: "FeatureCollection", features: [] }),
  ],
};

const benchData = (): Plugin => ({
  name: "railnet-bench-data",
  configurePreviewServer(server) {
    const headers = siteHeaders();
    server.middlewares.use((request, response, next) => {
      for (const [name, value] of headers) response.setHeader(name, value);
      const file = sample[(request.url ?? "").split("?")[0] ?? ""];
      if (!file) return next();
      response.setHeader("Content-Type", file[0]);
      response.end(file[1]);
    });
  },
});

const outDir = await mkdtemp(join(tmpdir(), "railnet-bench-"));
await build({ root, mode: "bench", logLevel: "warn", build: { outDir, emptyOutDir: true } });
const server = await preview({
  root,
  mode: "bench",
  logLevel: "warn",
  build: { outDir },
  preview: { host: "127.0.0.1", port: 0 },
  plugins: [benchData()],
});
const url = server.resolvedUrls?.local[0];
if (!url) throw new Error("the preview server has no address");

const browser = await chromium.launch({
  ...(process.env["CHROME_PATH"]
    ? { executablePath: process.env["CHROME_PATH"] }
    : { channel: "chrome" }),
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});
const problems: string[] = [];
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  page.on("console", (message) => {
    // The blocked basemap request is expected.
    if (message.location().url.startsWith("https://tiles.openfreemap.org/")) return;
    if (message.type() === "error") problems.push(message.text());
  });
  page.on("pageerror", (error) => problems.push(error.message));
  await page.route("https://tiles.openfreemap.org/**", (route) => route.abort());
  await page.addInitScript(() => {
    const tasks: { start: number; end: number }[] = [];
    (window as unknown as { longTasks: typeof tasks }).longTasks = tasks;
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        tasks.push({ start: entry.startTime, end: entry.startTime + entry.duration });
      }
    }).observe({ type: "longtask" });
  });

  const started = Date.now();
  await page.goto(url);
  await page.waitForFunction(() => (window.railnetBench?.shown.length ?? 0) > 0, null, {
    timeout: 300_000,
  });
  await waitIdle(page);
  console.log(
    `graph: ${nblocks} blocks, ${nlinks} links; GeoJSON ${(geojson.length / 1e6).toFixed(0)} MB`,
  );
  console.log(`first load to idle: ${Date.now() - started} ms (build already served)`);
  // Choosing a network in the list also zooms to it; time the selection without the
  // camera animation.
  await page.evaluate(() => {
    const { map } = window.railnetBench!;
    map.fitBounds = () => map;
  });

  const freight = INCLUDE_LABEL.includeFreight;
  const sidings = INCLUDE_LABEL.includeSidings;
  const steps: [string, (page: Page) => Promise<void>][] = [
    ["rule: freight off", (p) => clickCheckbox(p, freight)],
    ["rule: freight on", (p) => clickCheckbox(p, freight)],
    ["rule: sidings off", (p) => clickCheckbox(p, sidings)],
    ["rule: sidings on", (p) => clickCheckbox(p, sidings)],
    ["rule: gauge mode dual", (p) => selectGaugeMode(p, "dual")],
    ["rule: gauge mode per", (p) => selectGaugeMode(p, "per")],
    ["select: longest network", (p) => clickListItem(p, 0)],
    ["select: 2nd network", (p) => clickListItem(p, 1)],
    ["select: 30th network", (p) => clickListItem(p, 29)],
    ["select: clear", (p) => clickClose(p)],
  ];
  const times = new Map<string, { shown: number[]; idle: number[]; busy: number[] }>();
  for (let round = 0; round < rounds; round++) {
    for (const [label, act] of steps) {
      const { shown, idle, busy } = await timeStep(page, act);
      const entry = times.get(label) ?? { shown: [], idle: [], busy: [] };
      entry.shown.push(shown);
      entry.idle.push(idle);
      entry.busy.push(busy);
      times.set(label, entry);
      if (round === 0 && label.startsWith("select: ") && label !== "select: clear") {
        const blocks = await page.evaluate(
          () => document.querySelectorAll(".selected-network dd")[2]?.textContent ?? "?",
        );
        console.log(`${label}: ${blocks} blocks`);
      }
    }
  }
  const median = (values: number[]) =>
    values.toSorted((a, b) => a - b)[Math.floor(values.length / 2)]!;
  const repaint: number[] = [];
  for (let round = 0; round < rounds; round++) {
    const start = await page.evaluate(() => performance.now());
    repaint.push((await waitIdle(page)) - start);
  }
  // "states set": from the input event until the app has set every feature state;
  // "idle": until the map is idle again; "long tasks": the time in that span that the
  // main thread spent in tasks of 50 ms or more (the rest is mostly waiting for the
  // software GPU, and short tasks).
  const row = (cells: string[]) =>
    console.log(cells.map((cell, i) => (i === 0 ? cell.padEnd(26) : cell.padStart(11))).join(""));
  console.log(`median of ${rounds} rounds, ms`);
  row(["step", "states set", "idle", "long tasks"]);
  row(["repaint without changes", "", median(repaint).toFixed(0), ""]);
  for (const [label, { shown, idle, busy }] of times) {
    row([label, median(shown).toFixed(0), median(idle).toFixed(0), median(busy).toFixed(0)]);
  }
} finally {
  await browser.close();
  await server.close();
  await rm(outDir, { recursive: true, force: true });
}
if (problems.length > 0) {
  console.error(`console errors:\n${problems.join("\n")}`);
  process.exitCode = 1;
}

/**
 * Runs `act` (which dispatches one input event in the page and stores its time in
 * `window.benchStart`), then waits until the app has set every feature state and the
 * map has rendered and gone idle.
 */
async function timeStep(
  page: Page,
  act: (page: Page) => Promise<void>,
): Promise<{ shown: number; idle: number; busy: number }> {
  const before = await page.evaluate(() => window.railnetBench!.shown.length);
  await act(page);
  await page.waitForFunction((n) => window.railnetBench!.shown.length > n, before, {
    timeout: 120_000,
  });
  const idleAt = await waitIdle(page);
  return page.evaluate(
    async ([idle]) => {
      // Let the observer deliver the last entries; the times come from the entries.
      await new Promise((resolve) => setTimeout(resolve, 200));
      const { benchStart: start, longTasks } = window as unknown as {
        benchStart: number;
        longTasks: { start: number; end: number }[];
      };
      let busy = 0;
      for (const task of longTasks) {
        busy += Math.max(0, Math.min(task.end, idle!) - Math.max(task.start, start));
      }
      return { shown: window.railnetBench!.shown.at(-1)! - start, idle: idle! - start, busy };
    },
    [idleAt],
  );
}

/** Waits for the next idle event after a repaint; returns its performance.now(). */
function waitIdle(page: Page): Promise<number> {
  return page.evaluate(
    () =>
      new Promise<number>((resolve) => {
        const { map } = window.railnetBench!;
        map.once("idle", () => resolve(performance.now()));
        map.triggerRepaint();
      }),
  );
}

function clickCheckbox(page: Page, label: string): Promise<void> {
  return page.evaluate((text) => {
    const checkbox = [...document.querySelectorAll(".switch-row")]
      .find((element) => element.textContent?.includes(text))
      ?.querySelector("input");
    if (!checkbox) throw new Error(`no checkbox ${text}`);
    (window as unknown as { benchStart: number }).benchStart = performance.now();
    checkbox.click();
  }, label);
}

function selectGaugeMode(page: Page, mode: string): Promise<void> {
  return page.evaluate((value) => {
    // The gauge mode is the first radio group of the rules tab.
    const radio = document
      .querySelector(".rules .choice")
      ?.querySelector<HTMLInputElement>(`input[value="${value}"]`);
    if (!radio) throw new Error(`no gauge mode ${value}`);
    (window as unknown as { benchStart: number }).benchStart = performance.now();
    radio.click();
  }, mode);
}

function clickListItem(page: Page, rank: number): Promise<void> {
  return page.evaluate((index) => {
    const button = document.querySelectorAll<HTMLButtonElement>(".networks .network")[index];
    if (!button) throw new Error(`no list item ${index}`);
    (window as unknown as { benchStart: number }).benchStart = performance.now();
    button.click();
  }, rank);
}

function clickClose(page: Page): Promise<void> {
  return page.evaluate(() => {
    const button = document.querySelector<HTMLButtonElement>(".selection .icon-button");
    if (!button) throw new Error("no selection to clear");
    (window as unknown as { benchStart: number }).benchStart = performance.now();
    button.click();
  });
}
