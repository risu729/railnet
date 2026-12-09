# ADR 0001: OpenStreetMap as the track data source

Status: accepted (owner approved 2026-12-09 13:44 UTC (22:44 JST))
Date: 2026-12-09

## Context

railnet colours Japan's railway tracks by physically connected network. That needs, for
the whole country, the track geometry, the gauge of each track, and where tracks join
(switches), including freight lines, sidings and depots. Tracks that cross at grade or
on different levels must not count as joined.

## Options considered

1. National Land Numerical Information railway data (国土数値情報 N02): official and
   updated yearly, but passenger lines only, without freight lines, sidings or gauge,
   and line-level rather than track-level geometry.
2. Overture Maps transportation segments: global and regularly released, but gauge is
   only `standard_gauge` or `narrow_gauge`, which cannot separate 1067 mm, 1372 mm and
   762 mm networks.
3. 配線略図.net: field-surveyed track diagrams (CC BY 4.0), but schematic SVGs without
   coordinates, mostly around Kanto.
4. OpenStreetMap: track-level ways with `gauge`, `usage`, `service` and shared nodes at
   switches, nationwide, under the ODbL. Quality varies by place: missing joins,
   missing `gauge`, and suspended lines tagged as active.

## Decision

Choose option 4. Read the whole-Japan Geofabrik extract `asia/japan-latest.osm.pbf`
(about 2.0 GB; regional files would cut joins at their borders) and update it with
`pyosmium-up-to-date` on later runs. Extract with Python (a uv project) and pyosmium
(`osmium` on PyPI, 4.3.x) in two passes: a `railway` key filter with back references
into a small file, then geometry, without a full node-location index. Record the OSM
replication timestamp in the output.

Correct OSM with `data/overrides.yaml`, keyed by OSM way ID (or node ID for joins),
where every entry carries a `source:` URL. Use N02 and 配線略図.net only to cross-check
and as cited evidence, never as automatic input.

## Consequences

- The output is a database derived from OSM and is published under the ODbL with
  "© OpenStreetMap contributors"; the overrides are published under the ODbL too. The
  code stays MIT.
- OSM errors show up as wrong networks, so validation is required from the start: an
  expected-connectivity file checked against real builds, and a build report (track
  without `gauge`, rail ends within 5 m that do not share a node, per-network length
  change against the previous build).
- The weekly build downloads a 2 GB file and must follow Geofabrik's download guidance;
  CI never downloads it.

## Verification

- CI runs the pipeline on synthetic OSM fixtures in `tests/fixtures/`.
- The first real build checks the assumptions listed under
  [unverified](../data.md#unverified-as-of-2026-12-09) and the expected-connectivity
  file; the build report is reviewed before the first deployment.
