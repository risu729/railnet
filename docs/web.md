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
| `src/networks/` | Rules, the union-find computation, the Web Worker that runs it, and the boundaries the rules cut |
| `src/map/` | MapLibre map, basemap, track layers, per-block feature state and the network palette |
| `src/ui/` | React components: the panel's tabs (rules, display and legend, network list, build information), the selection card and shared controls |
| `test/` | `bun test` unit tests |
| `scripts/` | Development sample, benchmarks and Worker asset assembly |
| `public/_headers` | Response headers for the Worker's static assets |
| `wrangler.jsonc` | Cloudflare Worker configuration (not deployed) |

## Loading data

1. `latest.json` (fetched with `cache: "no-cache"`) gives the build ID.
2. `graph/<build_id>/graph.meta.json` and `graph.bin` are fetched together. The reader
   checks that the build ID is a single path segment (word characters, dots and hyphens,
   not starting with a dot), the magic `SNRG`, the version, that the counts match the
   metadata, the exact byte length, zero padding, that every block has at least one
   gauge bit and no bit outside `meta.gauges`, every name, kind, status and flag value,
   that every length is finite and not negative, that every bounding box is one (finite,
   west not east of east, south not north of north, within ±180° and ±90°), and that
   every link joins two distinct existing blocks. Any mismatch is an error shown in the
   panel, not a partly drawn map.
3. The tracks come from the vector tiles `tiles/<build_id>/{z}/{x}/{y}.pbf` (layers
   `track` and `boundary`, source `maxzoom` 12 so that MapLibre overzooms beyond it,
   `promoteId: { track: "block", boundary: "link" }`).
4. While the page is open, it fetches `latest.json` again every 15 minutes and when
   the tab becomes visible (at most once a minute). When the build ID has changed, the
   panel offers to reload the page; nothing changes until the viewer reloads.

When `latest.json` is missing (404, or the HTML page a dev server returns instead), the
app loads the development sample from `sample/` instead: `graph.meta.json`,
`graph.bin`, `tracks.geojson` and `boundaries.geojson`, drawn as two GeoJSON sources
(`promoteId: "block"` and `promoteId: "link"`) with the same properties as the tiles'
two layers. The panel says that the
sample is shown. The sample is synthetic
(the Seikan example plus a few lines around Aomori and Hakodate with approximate
coordinates), is written by `scripts/make-sample.ts` and is not committed.

## Network computation

`src/networks/compute.ts` implements [the rules](connectivity.md#rules): a block is
enabled when it passes every `include*` switch; union-find (path halving, union by
size) runs over (block, gauge) nodes in `per` mode and over blocks in `dual`
mode. Networks are numbered by rank, longest first, with ties going to the network
that holds the lowest block index, so the same graph and rules always give the same
numbers. For each block the result gives a primary network and, for a
multi-gauge block in `per` mode, a secondary one (the lower rank is primary). For each
network it gives the total length (a dual-gauge block counts in both of its networks),
the gauge bitmask, the number of blocks, and the representative name: the name with the
largest total block length in the network.

The computation runs in a module Web Worker (`src/networks/worker.ts`). The main
thread sends the worker its own copy of `graph.bin` once (transferred), then sends
the rules; the result's typed arrays are transferred back. Only the answer to the
latest request is applied. If the worker fails to start, crashes later or sends a
message that cannot be read, the waiting request and every later one fail with that
error, which the panel shows.

Benchmark (`mise run //apps/web:bench`, not run in CI): a random graph of 200,000
blocks and 300,000 links (9.4 MB `graph.bin`, with the bounding boxes), bun 1.4.5 on
a cloud VM, 2026-12-10: parsing and validation 11 ms; one computation 49 to 84 ms
(median per rule set over 7 runs, after warm-up) with 11,000 to 67,000 networks.
WebAssembly is not needed at this size.

Browser benchmark (`mise run //apps/web:bench-browser`, not run in CI): the same random
graph served as the development sample (a 45 MB GeoJSON with one short line per block
on a grid over Japan), the app built with `--mode bench`, headless Chrome for Testing
158 with software WebGL (SwiftShader, no GPU) on the same VM, 2026-12-09, median of 3
rounds. Times run from the input event to the moment the map is idle again; choosing
a network in the list is timed without its zoom animation.

| Step | Before | After | After: until every feature state is set |
| --- | --- | --- | --- |
| Switch a rule (freight, sidings, gauge mode) | 4.6 to 5.2 s | 3.7 to 4.1 s | 0.4 to 0.6 s (before: 2.8 to 3.3 s) |
| Select the longest network (116,708 blocks) | 9.3 s | 6.9 s | 3.4 s |
| Select a 14-block network instead | 9.2 s | 5.8 s | 2.6 s |
| Select an 11-block network instead | 9.0 s | 1.8 s | 0.4 s |
| Clear the selection | 6.6 s | 3.0 s | 0.01 s |

"Before" is the version that set five keys on every changed block and changed
data-driven paint properties on every selection, which made MapLibre lay out the
whole source again. The main thread is busy for nearly all of the remaining time;
with software WebGL much of it is drawing (clearing the selection is mostly the
300 ms opacity transition, drawn frame by frame), so a machine with a GPU is faster.
Choosing a network in the list takes about 0.4 s longer than clearing before any state
is set; that was measured when the zoom target came from `querySourceFeatures` over
the loaded tiles, before the per-block bounding boxes.

## Map

- Basemap: the OpenFreeMap Positron style, fetched first with a timeout. If it cannot
  be loaded, the map uses a plain background and the panel says so; the tracks still
  render.
- Attribution: the track source carries "© OpenStreetMap contributors", and
  "OpenFreeMap" is added when the basemap loaded. The attribution control is not
  compact, so the text is always visible; the panel's 情報 tab repeats the OSM credit.
- `localIdeographFontFamily` draws Japanese labels with local fonts.
- Layers on the track source, below the basemap's first label layer: `track`
  (`status` 0), `track-suspended` (`status` 1, dashed), `track-dual` (only features
  with `multi_gauge` 1: a dashed overlay in the secondary network's colour),
  `track-selected` and `track-selected-suspended` (the selected network drawn again,
  wider, on top) and `track-hit` (wide and transparent, for clicks and taps). Sidings
  (`flags` bit 2) are thinner. The display choice 線の太さ multiplies every width
  (`lineWidth` in `src/map/layers.ts`); changing it sets `line-width` on the drawn
  layers, which MapLibre lays out again because the width reads `flags`, but it reads
  no feature state. The app therefore applies a new width 250 ms after the slider
  stops. The click layer is 14 px wide, times the width when it is over 100%.
- Feature state per block: `color` (the primary network's colour, or the translucent
  disabled grey, or transparent while the display choice for that grey is off),
  `color2` (only on multi-gauge blocks: the secondary network's colour,
  or transparent) and `sel` (1 when the selected network is the block's primary one, 2
  when it is the secondary one). After a computation or a selection change, the app
  sets only the keys whose values changed, at most 40,000 `setFeatureState` calls per
  animation frame; a newer call cancels the rest of an older one.
- No paint property that reads feature state ever changes: MapLibre lays out every
  tile of a source again when a data-driven paint property changes. A selection
  therefore sets `sel` on the blocks that enter or leave it, and dims the other layers
  by changing their constant `line-opacity` (the display choice
  網を選んだときのほかの線の濃さ, 20% by default). A click ignores blocks drawn in no
  colour.
- Colours: a network's colour depends only on its own tracks, so a rule change keeps the
  colour of every network it does not change (owner, 2026-12-10 02:27 UTC (11:27 JST):
  「オプション変えても色変わらないようにして」「関係ないとこの色ね」). The palette is 16
  hand-picked distinct colours, then golden-angle hues. Each network has an anchor: its
  node (block and gauge bit) on the longest block, preferring blocks that no `include*`
  switch disables and that are not linear-motor track; ties go to the lowest block and
  bit. The networks under the default rules are the reference, and each takes the colour
  of its rank, so the 16 longest get the hand-picked colours. A network whose anchor is
  a reference network's anchor takes that colour; under the default rules every network
  does. Any other network, such as the part of a split network that lost the anchor,
  takes one of the first 32 palette colours (the 16 hand-picked ones and the first 16
  hues), chosen by a hash of its anchor, skipping those of the reference networks its
  blocks are in or linked to. Two neighbours that are both new can still share one: on
  the 2026-12-08 build, 3 of the 200 pairs of linked networks of 2 km or more do under
  `powerMode: "current"` and 3 of 214 under `"system"`; for any other single switch none
  do. Networks shorter than 2 km are grey, and disabled blocks light grey and
  translucent (`src/networks/compute.ts`, `color`, and `src/map/palette.ts`).
- Clicking a track selects its network (the primary one; the panel offers both for a
  dual-gauge block), highlights it and dims the rest, and the panel shows the clicked
  track: name, kind, gauge, electrification (such as 直流 1500 V・架線), train
  protection where the clicked feature has the tile property `protection` (such as
  ATC（DS）; it is not in the graph, so it is shown for the clicked way only; below zoom
  12 tippecanoe can merge a line into a neighbour, which then shows the neighbour's
  value, as it does for the block), state and
  flags (such as リニアモーター), and length. Choosing a network in the list selects and
  zooms to it without showing a clicked track; one of its blocks holds the selection, so
  it follows the network when the rules change. The zoom target is the union of the
  network's block bounding boxes from `graph.bin`, up to zoom 15, so a short network
  that no loaded tile shows is found too.
- Boundary markers: the symbol layer `boundary` (a ▲ drawn into an image at start-up)
  shows the points of the tiles' `boundary` layer, or of `sample/boundaries.geojson`,
  from zoom 9. Every point is in the layer, and feature state `cut` per link makes it
  visible, so a change of rules sets the state of the links that changed and lays out
  no tile again. The app finds the cut links on the main thread (one pass over the
  links, [boundaries](connectivity.md#boundaries)). Clicking a visible marker opens a
  popup that names the reasons, such as 軌間が違う（1067 mm と 1435 mm）, instead of
  selecting a track; a change of rules closes it.

## Interface

The panel (a bottom sheet below 720 px width, opened and closed with the ルールと一覧 /
閉じる button in its dark header) has a status line under the header (loading,
computing, a load error, or a new build with a reload button; on a wide screen the
loading and computing line floats over the top of the panel's body, so the controls do
not move while the networks are computed), the selected network when there is one, and
four tabs (the WAI-ARIA tabs pattern: arrow keys, Home and End; every panel stays
mounted, so the network list keeps how far it was expanded). Icons are from
`lucide-react`.

- 分け方: only the rules that cut networks. 軌間 (the two gauge modes as radio
  options); 同じ車両が自分で走れる範囲 (the 電化 choice as radio options, with a
  one-line hint that an electric car keeps to one supply and that track whose
  electrification is unknown is split off, and the リニアモーターの線を分ける switch);
  網に含める線路 (the five include switches, each with an icon). Below them,
  初期設定に戻す and a button that copies the page's URL, which holds the rules.
- 表示: display choices that change no network, kept apart from the rules at the owner's
  request (2026-12-09 20:39 UTC (05:39 JST on 12-10)). 地図に出すもの: the boundary
  markers (車両が先へ行けない境目（▲）, on by default) and the track no network takes
  (どの網にも入らない線路（灰色）, on by default). 線: 線の太さ (50% to 300% of the
  default widths, 100% by default) and 網を選んだときのほかの線の濃さ (0% to 60%, 20% by
  default), added at the owner's request (2026-12-10 04:15 UTC (13:15 JST):
  「表示タブで線の太さとか調整できるように」). A button sets them back to their
  defaults. They are kept in `localStorage` as `railnet:display:v1`
  (`src/ui/display.ts`), not in the hash. Below them is a legend drawn like the map's
  layers (network colours, suspended, a block in two networks, sidings, networks under
  2 km, track no network takes, and ▲).
- 網: the network list sorted by length, with its rank, a line-colour bar, the name,
  the gauges and the length (50 at a time; a selected network further down is shown on
  its own below the list instead of growing it). The tab shows the number of networks.
- 情報: what the map shows, the build information (OSM timestamp in Japan time, build
  ID, block and link counts and the computation time), links to the repository and to
  its issue forms, and the OSM credit.

The selected network is a card with the network's colour along its top edge: total
length, rank, number of blocks and gauges, a button that zooms to the whole network,
and for a clicked track its details (only the title is an `aria-live` region).

Rule choices are kept in `localStorage` (`railnet:rules:v1`) and in
the URL hash (`#rules=per-01110-any-0`: gauge mode; suspended, freight, sidings, tram
and isolated (展示・孤立した線路) as 0 or 1; power mode; splitLinear as 0 or 1), so a
view can be shared. Hashes and stored rules of older forms are not read (the owner
needs no compatibility with old links): an unreadable hash is ignored, and a stored
value that is no longer valid falls back to its default. The hash wins over the stored
choice, and a `hashchange` (for example the browser's back button, or a shared link
opened in the same tab) applies the rules it holds.

## Hosting

`wrangler.jsonc` describes an assets-only Worker named `railnet` with `./dist` as its
assets directory. `not_found_handling` stays at its default, so a missing tile answers
404 instead of `index.html`. `public/_headers` (copied into the build) sets, for
every path, `X-Content-Type-Options: nosniff` and a Content-Security-Policy that
allows scripts, workers and styles from the site only and fetches from the site and
`https://tiles.openfreemap.org` (the basemap's style, tiles, glyphs and sprites);
`Content-Type: application/x-protobuf` and a one-year immutable cache for `/tiles/*`;
the same cache for `/graph/*` and `/assets/*` (their paths change with every build);
and `max-age=60, must-revalidate` for `/latest.json`.

The real data is wired in like this:

1. The pipeline writes `latest.json`, `graph/` and `tiles/` to the repository's
   `dist/`.
2. `mise run //apps/web:assets` builds the app into `apps/web/dist/`, removes the
   development sample, copies the pipeline's output in without tippecanoe's
   `tiles/<build_id>/metadata.json` (unused, and `/tiles/*` is served as protobuf), and
   fails above the 20,000-file budget
   ([ADR 0003](adr/0003-static-tiles-on-workers-assets.md)).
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
| `mise run //apps/web:bench-browser` | Benchmark the map in headless Chrome (not in CI) |
| `mise run //apps/web:ci` | Type check, tests and build; part of `mise run check` |

## Not done yet

- `test/expected-graph.test.ts` reads the pipeline's fixture graph from
  `tests/fixtures/expected-graph/` and checks every rule combination for consistent
  networks; with a `partitions.json` there
  (`{"per-01110-any-0": [[block, ...], ...], ...}`, the networks of each listed
  combination) it also compares the networks. The pipeline writes the fixture graph but
  no `partitions.json` yet, so the comparison is skipped with a message
  ([ADR 0002](adr/0002-client-side-connectivity-rules.md#verification)).
- No browser tests run in CI; the map was checked by hand in headless Chromium with the
  sample, and with the browser benchmark.
