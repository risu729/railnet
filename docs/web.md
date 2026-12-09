# Web app

`apps/web/` is a Vite, React and TypeScript app (bun) that draws the tracks with
`maplibre-gl` and colours them by network. It reads the files described in
[connectivity](connectivity.md#published-files) and computes networks in the browser
([ADR 0002](adr/0002-client-side-connectivity-rules.md)).

## Layout

| Path | Contents |
| --- | --- |
| `src/graph/format.ts` | `latest.json`, `graph.meta.json` and `graph.bin` reader with validation |
| `src/graph/encode.ts` | `graph.bin` writer, used only by the tests and scripts |
| `src/graph/load.ts` | Finds the current build, or falls back to the development sample |
| `src/networks/` | Rules, the union-find computation, and the Web Worker that runs it |
| `src/map/` | MapLibre map, basemap, track layers and the network palette |
| `src/ui/` | React components: rule panel, network list, selection, build information |
| `test/` | `bun test` unit tests |
| `scripts/` | Development sample, benchmark and Worker asset assembly |
| `public/_headers` | Response headers for the Worker's static assets |
| `wrangler.jsonc` | Cloudflare Worker configuration (not deployed) |

## Loading data

1. `latest.json` (fetched with `cache: "no-cache"`) gives the build ID.
2. `graph/<build_id>/graph.meta.json` and `graph.bin` are fetched together. The reader
   checks the magic `SNRG`, the version, that the counts match the metadata, the exact
   byte length, zero padding, every gauge bit, name, kind, status and flag value, and
   that every link joins two distinct existing blocks. Any mismatch is an error shown in
   the panel, not a partly drawn map.
3. The tracks come from the vector tiles `tiles/<build_id>/{z}/{x}/{y}.pbf` (layer
   `track`, source `maxzoom` 12 so that MapLibre overzooms beyond it,
   `promoteId: "block"`).

When `latest.json` is missing (404, or the HTML page a dev server returns instead), the
app loads the development sample from `sample/` instead: `graph.meta.json`,
`graph.bin` and `tracks.geojson`, drawn as a GeoJSON source with
`promoteId: "block"`. The panel says that the sample is shown. The sample is synthetic
(the Seikan example plus a few lines around Aomori and Hakodate with approximate
coordinates), is written by `scripts/make-sample.ts` and is not committed.

## Network computation

`src/networks/compute.ts` implements [the rules](connectivity.md#rules): a block is
enabled when it passes every `include*` switch; union-find (path halving, union by
size) runs over (block, gauge) nodes in `per` mode and over blocks in `dual` and `any`
mode. Networks are numbered by rank, longest first, with ties going to the network
that holds the lowest block index, so the same graph and rules always give the same
numbers and colours. For each block the result gives a primary network and, for a
multi-gauge block in `per` mode, a secondary one (the lower rank is primary). For each
network it gives the total length (a dual-gauge block counts in both of its networks),
the gauge bitmask, the number of blocks, and the representative name: the name with the
largest total block length in the network.

The computation runs in a module Web Worker (`src/networks/worker.ts`). The main
thread sends the worker its own copy of `graph.bin` once (transferred), then sends
the rules; the result's typed arrays are transferred back. Only the answer to the
latest request is applied.

Benchmark (`mise run //apps/web:bench`, not run in CI): a random graph of 200,000
blocks and 300,000 links (5.4 MB `graph.bin`), bun 1.4.5 on a 4-core 2.1 GHz Xeon
cloud VM, 2026-12-09: parsing and validation 7 to 9 ms; one computation 44 to 110 ms
(median per rule set over 7 runs, after warm-up) with 11,000 to 67,000 networks.
WebAssembly is not needed at this size.

## Map

- Basemap: the OpenFreeMap Positron style, fetched first with a timeout. If it cannot
  be loaded, the map uses a plain background and the panel says so; the tracks still
  render.
- Attribution: the track source carries "© OpenStreetMap contributors", and
  "OpenFreeMap" is added when the basemap loaded. The attribution control is not
  compact, so the text is always visible; the panel repeats the OSM credit.
- `localIdeographFontFamily` draws Japanese labels with local fonts.
- Layers on the track source, below the basemap's first label layer: `track`
  (`status` 0), `track-suspended` (`status` 1, dashed), `track-dual` (dashed overlay in
  the secondary network's colour, visible only where a block has one) and `track-hit`
  (wide and transparent, for clicks and taps). Sidings (`flags` bit 2) are thinner.
- After each computation the app sets feature state per block: `net`, `net2`,
  `color`, `color2` and `on`. Only blocks whose networks or colours changed are
  updated, 40,000 per animation frame; a newer result cancels the rest of an older one.
  Selection changes paint expressions only, not feature state.
- Colours: 16 hand-picked distinct colours for the 16 longest networks, then
  golden-angle hues; networks shorter than 2 km are grey, and disabled blocks light
  grey and translucent.
- Clicking a track selects its network (the primary one; the panel offers both for a
  dual-gauge block), highlights it and dims the rest. Choosing a network in the list
  zooms to it.

Known limit: the graph carries no geometry, so zooming to a network uses the features
of the tiles that are loaded. From the initial view of all of Japan the low-zoom tiles
cover every network that tippecanoe kept at that zoom; a network outside every loaded
tile is highlighted but not zoomed to.

## Interface

The panel (a bottom sheet below 720 px width) has the rules (軌間の扱い and the five
switches), the selected network, the network list sorted by length (50 at a time),
and the build information: OSM timestamp in Japan time, build ID, block and link
counts and the computation time. Rule choices are kept in `localStorage`
(`senro:rules:v1`) and in the URL hash (`#rules=per-01111`: gauge mode, then
suspended, freight, sidings, tow-only and tram as 0 or 1), so a view can be shared;
the hash wins over the stored choice.

## Hosting

`wrangler.jsonc` describes an assets-only Worker named `senro` with `./dist` as its
assets directory. `not_found_handling` stays at its default, so a missing tile answers
404 instead of `index.html`. `public/_headers` (copied into the build) sets
`Content-Type: application/x-protobuf` and a one-year immutable cache for `/tiles/*`,
the same cache for `/graph/*` and `/assets/*` (their paths change with every build),
and `max-age=60, must-revalidate` for `/latest.json`.

The real data is wired in like this:

1. The pipeline writes `latest.json`, `graph/` and `tiles/` to the repository's
   `dist/`.
2. `mise run //apps/web:assets` builds the app into `apps/web/dist/`, removes the
   development sample, copies the pipeline's output in, and fails above the 20,000-file
   budget ([ADR 0003](adr/0003-static-tiles-on-workers-assets.md)).
3. The deploy step (not wired, [delivery](delivery.md#deployment-not-wired)) uploads
   `apps/web/dist/` with Wrangler.

For local work with real data, the dev and preview servers serve `latest.json`,
`graph/` and `tiles/` from the repository's `dist/` when `dist/latest.json` exists
(`vite.config.ts`), with 404 for missing files.

## Tasks

| Task | What it does |
| --- | --- |
| `mise run //apps/web:dev` | Write the sample, then start the Vite dev server |
| `mise run //apps/web:test` | `bun test` |
| `mise run //apps/web:typecheck` | `tsc --noEmit` over the app, tests and scripts |
| `mise run //apps/web:build` | Write the sample, then `vite build` into `apps/web/dist/` |
| `mise run //apps/web:preview` | Build, then serve the build locally |
| `mise run //apps/web:assets` | Build and add the pipeline's output for the Worker |
| `mise run //apps/web:bench` | Benchmark the computation (not in CI) |
| `mise run //apps/web:ci` | Type check, tests and build; part of `mise run check` |

## Not done yet

- The tests do not yet read a `graph.bin` produced by the pipeline from the synthetic
  OSM fixtures ([ADR 0002](adr/0002-client-side-connectivity-rules.md#verification));
  that needs the pipeline.
- No browser tests run in CI; the map was checked by hand in headless Chromium with the
  sample.
