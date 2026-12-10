# Connectivity model and graph format

This is the contract between the pipeline (`pipeline/`) and the web app (`apps/web/`).
A change to it changes both sides and this document in the same PR. The design and its
alternatives are in [ADR 0002](adr/0002-client-side-connectivity-rules.md).

## Included OSM ways

- `railway=rail`, `narrow_gauge`, `subway`, `light_rail`, `tram`, `monorail` and
  `funicular` (ケーブルカー).
  `railway:preserved=yes` track (and the older `railway=preserved`) counts as active
  rail.
- `railway=disused`, and `disused:railway=<one of the kinds above>` on a way without
  another `railway` value, get status suspended: in OSM, disused means the rails are
  still in place. `disused:railway=platform` and the like, and a way that is also
  `railway=abandoned`, stay excluded. Disused track whose `end_date` is on or before the
  date of the OSM data is taken as a line that has been abolished (廃止) although its
  rails remain, such as 札沼線 北海道医療大学–新十津川 (`end_date` there is the last day
  of service), and is excluded too. A later `end_date` is an abolition still to come:
  久留里線 久留里–上総亀山, suspended until it is abolished on 2027-04-01, stays
  suspended. OSM has no tag for abolition alone, so the build report lists every such
  line by name and date, and an override with `status` brings back one that is only
  suspended.
- Ways that `data/overrides.yaml` adds or changes ([data](data.md#overrides)). An
  override can add a way only if it has a `railway` or `disused:railway` key (for
  example `railway=abandoned` track whose rails remain); it is then kind `rail` unless
  a lifecycle tag names another kind.

Excluded: `construction`, `abandoned`, `razed`, `proposed`, `miniature`,
trolleybuses and aerialways.

## Segments

A segment is a piece of an OSM rail way between junction nodes. Two segments connect at
a node only if the node is a real join: a shared node where the track continues, or a
switch. A `railway=railway_crossing` node (a diamond crossing) is never a join.
Grade-separated crossings should not share nodes in OSM, but some do: a shared node
that every way there passes through, two of them on different levels, is treated as a
`railway=railway_crossing` node. Two ways are on different levels when their `layer`
values differ as numbers and one of them is on a `bridge` or in a `tunnel` while the
other is not (`tunnel=building_passage` and `tunnel=avalanche_protector` are at ground
level);
two ways that are both in tunnels or both on bridges count as one level, since the
`layer` tags of the tracks at a subway junction often differ although they join. Where a
way ends at the node, the node stays a join whatever the levels: it is a switch or the
end of a bridge or a tunnel, and the level tags of such ways often differ only in how
they were tagged (subway sidings and connecting tracks). The build report lists these
nodes, and lists a `force_split` entry that only repeats this rule (every way passes
through, on different levels) as an override that changes nothing.

The pipeline splits every included way at each node that two included ways (or both
ends of a closed way) share. At a shared node all segment ends connect, except:

- At a `railway=railway_crossing` node, a way only continues straight through. A way
  that passes through the node keeps its two sides connected; ways that end there are
  paired with the arm that continues them most straight (within 30°), so a line split
  into two ways at a crossing stays connected while the crossing line stays separate.
  The direction of an arm is measured from the node to the point 15 m along it, so a
  short kinked first edge does not decide it. A way that ends at a crossing without a
  straight partner is listed in the build report.
- At a `force_split` node from the overrides, nothing connects: ways that end there are
  not joined to anything. A way that passes through the node stays continuous unless
  the entry lists it in `split_ways`; a listed way is cut at the node even when no other
  way reaches it. A node that is both a crossing and a `force_split` node follows
  `force_split`.
- `force_join` overrides make two node IDs one node.

### Automatic joins

OSM often draws a siding or depot track that stops a few metres short of the line it
leaves, or a roundhouse whose tracks end on a turntable that is not track itself. After
the overrides, the pipeline adds these joins, and lists each in the build report:

- Turntables and traversers: the dangling ends of included ways that lie inside a
  `railway=turntable` or `railway=traverser` outline, or within 2 m of it, become one
  node. A vehicle on the turntable can reach every track that ends on it.
- Dangling ends: a way end that no other included way shares is joined to the closest
  other track within 2 m (`SNAP_M`). The two ways must be on the same level (equal
  `layer`, and both or neither with `bridge` or with `tunnel`), and their `gauge` tags,
  when both have one, must share a gauge; monorail, rubber-tyred track and funiculars
  only join their own kind. Track centres come this close only where one track merges
  into the other: parallel tracks are about 3 m apart or more even on tramways. An end
  that lands within 0.5 m of a node of the other way joins that node; elsewhere a new
  node (a negative ID, never an OSM node) is added to the other way at that point.
- Neither rule touches a way end that is a `railway=railway_crossing` or `force_split`
  node or a node that ways on different levels pass through ([segments](#segments)),
  and an end within 5 m of such a node is never snapped: there the crossing and
  override rules alone decide what connects.

Rail ends that stay unjoined within 5 m of another track are still listed in the build
report.

Each segment has these attributes:

| Attribute | Values |
| --- | --- |
| gauges | Set of gauge keys, stored as a bitmask over `meta.gauges` |
| powers | Set of electrification keys, stored as a bitmask over `meta.powers` |
| kind | `rail`, `narrow_gauge`, `subway`, `light_rail`, `tram`, `monorail`, `funicular` |
| status | `0` active, `1` suspended |
| flags | Bitmask: `1` freight_only, `2` siding, `4` linear_motor, `8` isolated |

### Gauge keys

- Track gauges in millimetres as strings: `"1067"`, `"1372"`, `"1435"`, `"762"`,
  `"1000"` and any other value found.
- Pseudo-gauges for systems that are not steel wheel on steel rail: `"monorail"` and
  `"agt"` (rubber-tyred guideways, including rubber-tyred subways such as Sapporo's);
  and `"funicular"`, since a cable-hauled car never runs onto other track whatever
  the gauge of its rails.
- `"unknown"`, which connects only to `"unknown"`.

`gauge=1067;1435` sets both bits; values such as `1067 mm` and `standard` (1435) are
read too. A value the pipeline cannot read (such as `1,067` or `narrow`, or the
unreadable part of `1067;foo`) is ignored, and the build report lists the way with the
raw value. `railway=monorail` is always `"monorail"` and `railway=funicular` always
`"funicular"`; `rubber_tyres=yes`, `tyres=rubber` or `wheels=rubber` makes a way
`"agt"`; an override can set any gauge key. `meta.gauges` lists the numeric gauges in
ascending order, then `"monorail"`, `"agt"`, `"funicular"` and `"unknown"`. At most 32
keys fit the bitmask: when there are more, the numeric gauges with the least track
length become `"unknown"` until they fit (one bit stays for `"unknown"`), and the build
report lists them.

A segment without a readable `gauge` takes its gauge from its connected neighbours when
that is unambiguous; otherwise it gets `"unknown"`, and the build report lists it. A
connected run of segments without `gauge` takes the gauge set of its neighbours when
they all have the same set, otherwise the one gauge common to all of them; with no
neighbours or nothing in common it is `"unknown"`. Only steel-rail neighbours count:
a neighbour whose gauges include `"monorail"`, `"agt"`, `"funicular"` or `"unknown"` is
ignored, so a rail never takes a pseudo-gauge from a monorail, a rubber-tyred line or a
funicular.

### Flags

- `1` freight_only: `usage=freight` or `usage=industrial` on a line without passenger
  service, or operator JR貨物 (JR Freight) or a 臨海鉄道 (port railway). The pipeline
  reads "without passenger service" as "not a member of a passenger route relation"
  (`route=train`, `subway`, `light_rail`, `tram`, `monorail` or `funicular`), and
  matches the operator on `日本貨物鉄道`, `JR貨物` or `臨海鉄道` in `operator`. An
  override's `freight_only: true` or `false` sets or clears the flag.
- `2` siding: `service=siding`, `yard`, `spur` or `crossover`, or `usage=industrial` on
  a private siding. A `usage=industrial` way is a private siding (専用線), so it gets
  both siding and freight_only.
- `4` linear_motor: track for cars driven by linear motors
  ([below](#electrification-and-drive)).
- `8` isolated: track that is not part of a working line ([below](#isolated-track)).

### Electrification and drive

The design and its alternatives are in
[ADR 0004](adr/0004-vehicle-compatibility.md).

Electrification keys are read from `electrified`, `voltage` and `frequency`:

- `dc:<volts>:<supply>` for `frequency=0`, for example `dc:1500:contact_line` or
  `dc:600:rail`; `ac:<volts>:<hertz>:<supply>` otherwise, for example
  `ac:20000:50:contact_line`. The supply is the `electrified` value: `contact_line`,
  `rail`, `4th_rail` or `ground-level_power_supply`.
- A `voltage` without `frequency` is direct current up to 3000 V; above that the
  electrification is unreadable.
- `;`-separated items of the three tags pair up one by one (a tag with one item
  applies to all), giving one key each; lists of different lengths are unreadable.
- `electrified=no` is `none`. A way without `electrified`, or with tags that cannot be
  read (`electrified=yes`, no `voltage`, a value that is not a number), takes its keys
  from its connected neighbours the way a missing gauge does; neighbours with `unknown`
  are ignored. What stays undecided is `unknown`, and the build report lists the ways
  and the unreadable tags.
- `meta.powers` lists the keys with direct current first by voltage, then alternating
  current by voltage and frequency, then `none` and `unknown`. At most 32 fit the
  bitmask: beyond that the keys with the least track length become `unknown`.

A way is linear-motor track (flag linear_motor) when it has `propulsion=linear_motor`,
when its `name`, or the name of a route relation it is in, is listed in a `name` entry
of `data/overrides.yaml`, or when a way
override sets `linear_motor: true`. A way that is none of these and is a member of a
passenger route relation is not. The rest (depots, sidings, connectors in no passenger
route) form connected runs that are linear-motor track when every known neighbour is,
and are not otherwise.

### Isolated track

Flag `8` isolated. OSM draws museum and display track, amusement rides and the rails
left of closed lines as ordinary `railway=rail`, with nothing on the track that tells
them apart, and a wrong `gauge` tag or a station track left active in a suspended
section leaves a short piece of track that the default rules cannot join to anything.
The pipeline therefore looks at pieces that the default rules join: it joins included
segments at every join where both have the same gauges and the same status, whatever
their electrification or flags. An active piece is part of a working line when

1. for a route relation that it carries (`route=railway`, `train`, `subway`,
   `light_rail`, `tram`, `monorail` or `funicular`, with a name; relations are told
   apart by their OSM ID, not their name), it shares a gauge with the longest active
   piece of that relation and reaches it over active track of any gauge; or
2. it has a way that is not a yard, siding or other `service` track and that has
   `usage=main` or `branch`, is a funicular, or is a named heritage or tourist railway
   (`usage=tourism`, `railway:preserved=yes` or `railway=preserved`, with a `name`),
   such as the SLスチーム号 at the 京都鉄道博物館; and it carries no route relation for
   which rule 1 fails. A museum's unnamed display and yard track is not such a way; or
3. it joins no other track at all, has a way with `usage=industrial`, `freight` or
   `military`, carries no route relation for which rule 1 fails, and has a switch (a
   join of three or more of its own segments, not counting the joins made on a mapped
   turntable or traverser) or such a way that is not `service` track or has a name: a
   private railway of its own, such as a steelworks' network, is a network, even when
   OSM tags all its track as sidings. A siding, yard or spur track without a switch or
   a name is not: it is a site's track cut off from what it serves, such as a track of
   a depot whose tracks meet only at a traverser.

A suspended piece is part of a working line when it joins one, sharing a gauge, so the
休止区間 switch still shows the suspended section of a line. Every other piece is
flagged isolated. That covers the rails of a line left elsewhere (short pieces mapped as
active in the middle of the suspended 肥薩線), a stub tagged with another gauge than its
line or a private siding with another gauge than the line it leaves, an unnamed siding
with two gauges at a dual-gauge station, active track reached only through a suspended
section, and track that reaches no line and is not a private railway, such as the rails
of a traverser in a depot, a depot track inside a building and an amusement ride.

Known limits: a way tagged with another gauge in the middle of a line is isolated on
its own, which leaves a gap; a line that is suspended throughout but keeps a short
piece mapped as active keeps that piece (it is the relation's longest active piece); and
a line of its own that has one way in another line's relation is isolated when it does
not reach that line. The build report lists the isolated pieces with their length, and
every network under 1 km under the default rules with its gauges, kinds and ways, so a
real line that loses its route relation shows up there.

## Blocks and links

A block is a maximal set of segments that are connected at real joins and have an
identical attribute tuple (gauges, powers, kind, status, flags). Under every rule a
block is either wholly enabled or wholly disabled, and it is internally connected.

A link is an unordered pair of distinct blocks that touch at a real join node.
Links are stored once, as (lower index, higher index), sorted.

Block indices follow the order of the lowest OSM way ID in each block, so a rebuild of
the same input gives the same indices.

### Names

Each block gets the name that covers most of its length, taken from the first of these
that its ways have: names of `route=railway` relations (the line, 路線), names of
service relations (`route=train`, `subway`, `tram`, `light_rail`, `monorail`,
`funicular`), the
way's `name` tag. Tile features carry the name of their own way in the same order of
preference.

## Rules

The viewer controls these rules; the defaults are in parentheses.

| Rule | Values |
| --- | --- |
| `gaugeMode` | `per` (default) or `dual` |
| `includeSuspended` | `false` |
| `includeFreight` | `true` |
| `includeSidings` | `true` |
| `includeTram` | `true` |
| `includeIsolated` | `false` |
| `powerMode` | `any` (default), `current` or `system` |
| `splitLinear` | `false` |

A block is enabled when it passes every `include*` switch: status suspended needs
`includeSuspended`, flag freight_only needs `includeFreight`, flag siding needs
`includeSidings`, kind `tram` needs `includeTram`, and flag isolated needs
`includeIsolated`.

A link between two enabled blocks is passable when the same car can run on:

- `powerMode`: `any` ignores electrification; `current` needs a common current
  (`dc`, `ac`, `none` or `unknown`, the first part of a key); `system` needs a common
  key. A block with two keys joins blocks with either, so it can bridge two systems.
- `splitLinear`: both blocks have flag linear_motor, or neither has.

Passable links are then joined in a Web Worker with union-find:

- `per`: the nodes are (block, gauge key) pairs. A link joins (A, g) with (B, g) for
  each g in gauges(A) ∩ gauges(B). A dual-gauge block yields two nodes that are not
  merged, so it belongs to two networks.
- `dual`: the nodes are blocks. A link joins A and B if gauges(A) ∩ gauges(B) is not
  empty, so dual-gauge blocks bridge networks.

The same filters apply in every gauge mode. The result gives each block a primary
network ID, and a secondary one for dual-gauge blocks in `per` mode. Each network has
its total length and a representative name, the name of its longest named line.

### Boundaries

A boundary is a link between two enabled blocks that the rules cut although the track
is joined, because the gauge, the electrification or the drive changes there. The
reasons, any of which can hold at one link:

- gauge: in `per` mode the two blocks have different gauge keys (the cars of some gauge
  stop there); in `dual` mode they have none in common;
- electrification: the `powerMode` filter above fails;
- drive: the `splitLinear` filter above fails.

A link that a rule cuts only because a block is disabled is not a boundary. The
pipeline places a point at every joint of a link whose blocks differ in gauge keys,
electrification keys or flag linear_motor (the tiles' `boundary` layer); the web app
shows the points of the links that the current rules cut, with the reasons.

### Seikan example

Both the pipeline and the web app test this case
([`tests/fixtures/mini.osm`](../tests/fixtures/mini.osm), ways 101 to 132). The fixture
has 1435 mm Shinkansen
blocks, 1067 mm conventional blocks on Honshu and Hokkaido, and one dual-gauge block
(`1067;1435`); the freight-only use of the 1067 mm side is modelled as a separate
1067 mm freight_only block.

| Rules | Networks |
| --- | --- |
| `per`, freight included | 2 (Shinkansen, conventional) |
| `per`, freight excluded | 3 (Shinkansen; conventional splits into Honshu and Hokkaido) |
| `dual` | 1 |

## Published files

`<build_id>` identifies one pipeline build: the OSM timestamp and the first 8 hex digits
of a SHA-256 over `graph.bin`, `graph.meta.json` without its `build_id`, the segment
GeoJSON and the boundary GeoJSON, for example `20261208T120000Z-cb7dd6e9`. Rebuilding
the same input with the same code gives the same ID. All paths are under the deployed
`dist/`.

### `latest.json`

```json
{ "build_id": "...", "osm_timestamp": "..." }
```

The web app reads it first to find the current build.

### `graph/<build_id>/graph.meta.json`

```json
{
  "version": 3,
  "build_id": "...",
  "osm_timestamp": "2026-12-09T00:00:00Z",
  "gauges": ["1067", "..."],
  "powers": ["dc:1500:contact_line", "..."],
  "kinds": ["rail", "..."],
  "names": ["東北本線", "..."],
  "nblocks": 0,
  "nlinks": 0
}
```

`osm_timestamp` is the ISO 8601 replication timestamp of the input extract.

### `graph/<build_id>/graph.bin`

Little-endian. Arrays follow each other without gaps, in this order:

| Field | Type | Count | Meaning |
| --- | --- | --- | --- |
| magic | 4 bytes | 1 | ASCII `SNRG` |
| version | u32 | 1 | `3` |
| nblocks | u32 | 1 | Number of blocks |
| nlinks | u32 | 1 | Number of links |
| gauges | u32 | nblocks | Bit i set = `meta.gauges[i]` |
| powers | u32 | nblocks | Bit i set = `meta.powers[i]` |
| name | u32 | nblocks | Index into `meta.names`; `0xFFFFFFFF` = no name |
| length_m | f32 | nblocks | Block length in metres |
| bbox | f32 | nblocks × 4 | West, south, east and north of the block's track in degrees, so the app can zoom to a network that no loaded tile shows |
| kind | u8 | nblocks | Index into `meta.kinds` |
| status | u8 | nblocks | `0` active, `1` suspended |
| flags | u8 | nblocks | Flag bitmask |
| padding | u8 | 0 to 3 | Zero bytes up to a multiple of 4 |
| links | u32 | nlinks × 2 | Block index pairs |

Block indices run from 0 to nblocks − 1.

The pipeline's reader is `decode_graph` in
[`pipeline/src/railnet_pipeline/graphbin.py`](../pipeline/src/railnet_pipeline/graphbin.py).
[`tests/fixtures/expected-graph/`](../tests/fixtures/expected-graph/) holds the
`graph.meta.json` and `graph.bin` built from `tests/fixtures/mini.osm` with
`tests/fixtures/overrides.yaml`; the pipeline's tests fail when a build of the fixture
no longer produces these exact bytes (regenerate them with
`mise run //pipeline:fixture`), and the web app's reader is checked against them.

### `tiles/<build_id>/{z}/{x}/{y}.pbf`

Mapbox Vector Tiles from tippecanoe, uncompressed, up to zoom 12. The vector layer
`track` has one feature per block, way name and train protection: the block's segments
with that name and protection,
joined end to end where exactly two of them meet (a `LineString`, or a
`MultiLineString` when they do not form one line). Tiles split features at their
edges. Each feature has these properties:

| Property | Type | Meaning |
| --- | --- | --- |
| `block` | integer | Block index, used as the MapLibre `promoteId` |
| `kind` | string | Kind name, such as `rail` |
| `status` | integer | As in `graph.bin` |
| `flags` | integer | As in `graph.bin` |
| `multi_gauge` | integer | `1` when the block has more than one gauge key, else `0`; the dual-gauge overlay layer filters on it |
| `name` | string | The way's name as described under [names](#names); absent when the way has none |
| `protection` | string | Train protection from the way's `railway:atc`, `railway:ats` and `railway:atacs`, for display only: `;`-separated items, `atc` for `yes`, `atc:DS` for a named system, none for `no`; absent when the way has none |

The vector layer `boundary` has one `Point` per [boundary](#boundaries) candidate: a
node where two blocks that differ in gauge keys, electrification keys or flag
linear_motor meet, one point per link and node. Its one property is `link`, the
index of the link in `graph.bin` (the MapLibre `promoteId` of this layer). tippecanoe
runs with `--drop-rate=1`, so no point is dropped at lower zooms (dropping applies to
points only; the `track` lines are not affected).

The web app colours features by network, and shows boundaries, through feature state.
The directory also holds tippecanoe's `metadata.json`.

tippecanoe runs with `--maximum-tile-bytes=2097152` (2 MiB, uncompressed; Workers
compresses tiles in transit) and `--coalesce-densest-as-needed`: below zoom 12, a tile
that is still too large merges some features into their neighbours, keeping every
line's geometry but showing it with a neighbour's properties. At zoom 12 no feature may
be dropped or merged: the tiles step fails when tippecanoe reports shrinking any zoom 12
tile, and nothing is published.
