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

## Validation

- An expected-connectivity file under `data/expected/`, built from the owner's table of
  networks updated to the current state, is checked against the real build in the
  scheduled data build.
- CI runs the pipeline on the small synthetic OSM fixtures in `tests/fixtures/` only.
- Every build writes a report: the length of track without `gauge`; rail ends within
  5 m of each other that do not share a node; the per-network length difference from
  the previous build. A large change fails the build and nothing is published.

## Unverified as of 2026-12-09

OSM data could not be read from the environment the design was written in, so these
are checked on the first real build:

- the share of track without `gauge`, mostly expected on sidings;
- whether dual-gauge track (Seikan Tunnel, Ou Main Line) is tagged
  `gauge=1067;1435`;
- whether the Tohoku and Tokaido Shinkansen tracks are connected at Tokyo Station;
- whether these lines connect to JR tracks: Tsugaru Railway, Konan Railway, Fukushima
  Transportation, Iwate Development Railway, Akita Nairiku Jukan Railway (at Takanosu).
