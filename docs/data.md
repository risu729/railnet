# Data

## Sources

| Source | Use | Licence |
| --- | --- | --- |
| [OpenStreetMap](https://www.openstreetmap.org/copyright), Geofabrik extract `asia/japan-latest.osm.pbf` | The only input to the tiles and the graph | [ODbL](https://opendatacommons.org/licenses/odbl/) |
| `data/overrides.yaml` | Reviewed corrections applied on top of OSM | Published under the ODbL with the output |
| [National Land Numerical Information railway data (国土数値情報 N02)](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N02-2024.html) | Cross-check only; nothing from it is published | CC BY 4.0 |
| [配線略図.net](https://www.haisenryakuzu.net/) | Cross-check and evidence cited in overrides; nothing copied | CC BY 4.0 ([terms](https://www.haisenryakuzu.net/about/kiyaku/)) |
| [OpenFreeMap](https://openfreemap.org/) Positron style | Background map in the web app, loaded from OpenFreeMap at view time | Built from OSM; the map shows "© OpenStreetMap contributors". No service guarantee ([terms](https://openfreemap.org/tos/)) |

Why OpenStreetMap and not the others: [ADR 0001](adr/0001-data-source-openstreetmap.md).
In short, OSM is the only nationwide source that has both track gauge and the physical
connections between tracks (shared nodes at switches). N02 has passenger lines only,
without freight lines, sidings or gauge. 配線略図.net draws schematic track diagrams
without coordinates, mostly around Kanto. Overture Maps is not used: its rail segments
classify gauge only as `standard_gauge` or `narrow_gauge`, which cannot tell 1067 mm
from 1372 mm or 762 mm.

## OpenStreetMap extract

- Whole Japan, not regional files: regional extracts cut connections at their borders.
  The file is about 2.0 GB.
- The first build downloads the extract; later builds update it with
  `pyosmium-up-to-date`, following Geofabrik's
  [guidance on responsible downloads](https://blog.geofabrik.de/index.php/2025/09/10/download-responsibly/).
- The OSM replication timestamp of the input is recorded in the output
  (`osm_timestamp` in `graph.meta.json` and `latest.json`).
- The extract, its replication state and the generated output are never committed, and
  CI never downloads them.

## Licences of the output

The generated tiles and graph are a database derived from OpenStreetMap and are
published under the ODbL. `data/overrides.yaml` is published under the ODbL too, since
it is merged into that database; corrections derived from the owner's own table are
published the same way. Every map view shows "© OpenStreetMap contributors". The code
is MIT.

N02 and 配線略図.net content is not redistributed. An override that rests on a
配線略図.net diagram records a fact read from it (for example that two tracks join)
with the page URL as `source:`, which also credits the site; the diagram itself is not
copied.

## Overrides

`data/overrides.yaml` corrects OSM where it is wrong or incomplete. Entries are keyed
by OSM way ID, or by node ID for joins, and every entry carries a `source:` URL
(an operator press release, a 配線略図.net page and the like). An entry can set:

- `gauge`;
- `status`: `active` or `suspended`;
- `tow_only`: the connection is usable only by towed movements;
- `force_join`: two node IDs that are one physical join;
- `force_split`: a shared node that is not a physical join.

The file is a YAML list. Each entry has exactly one target and a `source:` that must
be an `http` or `https` URL; the build stops on an invalid entry.

```yaml
- way: 123456789 # or a list of way IDs
  gauge: "1067;1435" # millimetres, or monorail, agt, unknown
  status: suspended # active or suspended
  tow_only: true
  source: https://example.com/press-release
  note: optional free text
- nodes: [111, 222]
  force_join: true
  source: https://example.com/track-diagram
- node: 333
  force_split: true
  source: https://example.com/track-diagram
```

The file has no entries yet: way and node IDs are chosen from the report of the first
real build. The override fields cannot mark a way freight_only, so the 1067 mm side of
the Seikan Tunnel, which OSM tags as one passenger line, stays connected when freight
track is excluded; the expected-connectivity check for that case is unverified.

## Validation

- [`data/expected/hokkaido-tohoku.yaml`](../data/expected/hokkaido-tohoku.yaml),
  built from the owner's 2022 table of networks updated to 2026-12-09 (留萌本線 gone,
  日高本線 苫小牧–鵡川 only, 根室本線 滝川–富良野 and 新得–根室, 北陸新幹線 to 敦賀,
  suspended sections of 津軽線 and 米坂線), is checked against every real build in the
  scheduled data build. Its checks say that named lines and stations are in one
  network (`same`), in different networks (`different`) or reach no enabled track
  (`absent`) under the default rules or the rules a check names. The connections the
  table lists but nobody has verified (津軽鉄道, 弘南鉄道, 福島交通, 岩手開発鉄道,
  秋田内陸縦貫鉄道 at 鷹巣, and others noted in the file) are `unverified: true`: they
  appear in the report but never fail the build. The format is documented in
  [`expected.py`](../pipeline/src/senro_pipeline/expected.py); a Python reference
  implementation of the viewer's rules
  ([`rules.py`](../pipeline/src/senro_pipeline/rules.py)) evaluates it.
- CI runs the pipeline on the small synthetic OSM fixtures in `tests/fixtures/` only:
  `mini.osm` with `overrides.yaml` and `expected.yaml`.
- Every build writes `work/report.md` and `work/report.json`: segment, block and link
  counts; length by kind and status; the length of track without `gauge` (split into
  inferred and unknown, with the unknown ways); rail ends within 5 m of another track
  node that they do not share; shared nodes where two ways pass through each other
  without `railway=railway_crossing`; the largest networks under the default rules;
  the expected-connectivity results; and the per-network length difference from the
  previous build.
- The previous-build comparison matches networks under the default rules by their
  representative name. A network of at least 20 km (in either build) whose length
  changes by more than 10% fails the build (`--min-network-km`,
  `--max-network-change`). A failed check or comparison makes the build exit with
  status 1; `tiles` then refuses to write `latest.json`, and nothing is published.

## Unverified as of 2026-12-09

OSM data could not be read from the environment the design was written in, so these
are checked on the first real build:

- the share of track without `gauge`, mostly expected on sidings;
- how rubber-tyred systems (Sapporo Municipal Subway, AGT lines) are tagged, and
  whether `rubber_tyres=yes`, `tyres=rubber` or `wheels=rubber` finds them, or overrides
  have to set `gauge: agt`;
- whether the station and line names in `data/expected/hokkaido-tohoku.yaml` match the
  OSM names, and whether freight stations such as 秋田港 are mapped as stations;
- whether dual-gauge track (Seikan Tunnel, Ou Main Line) is tagged
  `gauge=1067;1435`;
- whether the Tohoku and Tokaido Shinkansen tracks are connected at Tokyo Station;
- whether these lines connect to JR tracks: Tsugaru Railway, Konan Railway, Fukushima
  Transportation, Iwate Development Railway, Akita Nairiku Jukan Railway (at Takanosu).
