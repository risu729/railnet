# Connectivity model and graph format

This is the contract between the pipeline (`pipeline/`) and the web app (`apps/web/`).
A change to it changes both sides and this document in the same PR. The design and its
alternatives are in [ADR 0002](adr/0002-client-side-connectivity-rules.md).

## Included OSM ways

- `railway=rail`, `narrow_gauge`, `subway`, `light_rail`, `tram` and `monorail`.
  `railway:preserved=yes` track counts as active rail.
- `disused:railway=*` and `railway=disused` only where the rails remain; they get status
  suspended. Keep this conservative.
- Ways that `data/overrides.yaml` adds or changes ([data](data.md#overrides)).

Excluded: `funicular`, `construction`, `abandoned`, `razed`, `proposed`, `miniature`,
trolleybuses and aerialways.

## Segments

A segment is a piece of an OSM rail way between junction nodes. Two segments connect
at a node only if the node is a real join: a shared node where the track continues, or
a switch. A `railway=railway_crossing` node (a diamond crossing) is never a join.
Grade-separated crossings do not share nodes in OSM.

Each segment has these attributes:

| Attribute | Values |
| --- | --- |
| gauges | Set of gauge keys, stored as a bitmask over `meta.gauges` |
| kind | `rail`, `narrow_gauge`, `subway`, `light_rail`, `tram`, `monorail` |
| status | `0` active, `1` suspended |
| flags | Bitmask: `1` freight_only, `2` siding, `4` tow_only |

### Gauge keys

- Track gauges in millimetres as strings: `"1067"`, `"1372"`, `"1435"`, `"762"`,
  `"1000"` and any other value found.
- Pseudo-gauges for systems that are not steel wheel on steel rail: `"monorail"` and
  `"agt"` (rubber-tyred guideways, including rubber-tyred subways such as Sapporo's).
- `"unknown"`, which connects only to `"unknown"`.

`gauge=1067;1435` sets both bits. A segment without `gauge` takes its gauge from its
connected neighbours when that is unambiguous; otherwise it gets `"unknown"`, and the
build report lists it.

### Flags

- `1` freight_only: `usage=freight` or `usage=industrial` on a line without passenger
  service, or operator JR貨物 (JR Freight) or a 臨海鉄道 (port railway).
- `2` siding: `service=siding`, `yard`, `spur` or `crossover`, or `usage=industrial` on
  a private siding.
- `4` tow_only: set from `data/overrides.yaml` only, for connections that only towed
  movements use (for example the Toei Oedo Line's Shiodome connector).

## Blocks and links

A block is a maximal set of segments that are connected at real joins and have an
identical attribute tuple (gauges, kind, status, flags). Under every rule a block is
either wholly enabled or wholly disabled, and it is internally connected.

A link is an unordered pair of distinct blocks that touch at a real join node.

## Rules

The viewer controls these rules; the defaults are in parentheses.

| Rule | Values |
| --- | --- |
| `gaugeMode` | `per` (default), `dual` or `any` |
| `includeSuspended` | `false` |
| `includeFreight` | `true` |
| `includeSidings` | `true` |
| `includeTowOnly` | `true` |
| `includeTram` | `true` |

A block is enabled when it passes every `include*` switch: status suspended needs
`includeSuspended`, flag freight_only needs `includeFreight`, flag siding needs
`includeSidings`, flag tow_only needs `includeTowOnly`, and kind `tram` needs
`includeTram`. Links between enabled blocks are then joined in a Web Worker with
union-find:

- `per`: the nodes are (block, gauge key) pairs. A link joins (A, g) with (B, g) for
  each g in gauges(A) ∩ gauges(B). A dual-gauge block yields two nodes that are not
  merged, so it belongs to two networks.
- `dual`: the nodes are blocks. A link joins A and B if gauges(A) ∩ gauges(B) is not
  empty, so dual-gauge blocks bridge networks.
- `any`: the nodes are blocks, and every link joins.

The result gives each block a primary network ID, and a secondary one for dual-gauge
blocks in `per` mode. Each network has its total length and a representative name, the
name of its longest named line.

### Seikan example

Both the pipeline and the web app test this case. The fixture has 1435 mm Shinkansen
blocks, 1067 mm conventional blocks on Honshu and Hokkaido, and one dual-gauge block
(`1067;1435`); the freight-only use of the 1067 mm side is modelled as a separate
1067 mm freight_only block.

| Rules | Networks |
| --- | --- |
| `per`, freight included | 2 (Shinkansen, conventional) |
| `per`, freight excluded | 3 (Shinkansen; conventional splits into Honshu and Hokkaido) |
| `dual` or `any` | 1 |

## Published files

`<build_id>` identifies one pipeline run. All paths are under the deployed `dist/`.

### `latest.json`

```json
{ "build_id": "...", "osm_timestamp": "..." }
```

The web app reads it first to find the current build.

### `graph/<build_id>/graph.meta.json`

```json
{
  "version": 1,
  "build_id": "...",
  "osm_timestamp": "2026-12-09T00:00:00Z",
  "gauges": ["1067", "..."],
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
| version | u32 | 1 | `1` |
| nblocks | u32 | 1 | Number of blocks |
| nlinks | u32 | 1 | Number of links |
| gauges | u32 | nblocks | Bit i set = `meta.gauges[i]` |
| name | u32 | nblocks | Index into `meta.names`; `0xFFFFFFFF` = no name |
| length_m | f32 | nblocks | Block length in metres |
| kind | u8 | nblocks | Index into `meta.kinds` |
| status | u8 | nblocks | `0` active, `1` suspended |
| flags | u8 | nblocks | Flag bitmask |
| padding | u8 | 0 to 3 | Zero bytes up to a multiple of 4 |
| links | u32 | nlinks × 2 | Block index pairs |

Block indices run from 0 to nblocks − 1.

### `tiles/<build_id>/{z}/{x}/{y}.pbf`

Mapbox Vector Tiles from tippecanoe, uncompressed, up to zoom 12. The vector layer
`track` has one feature per segment piece with the integer property `block` (the
block index, used as the MapLibre `promoteId`) and the properties `kind`, `status`,
`flags`, `name` and `multi_gauge` (1 when the block has more than one gauge key, else
0). The web app colours features by network through feature state.
