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
  `railnet-pipeline update-extract`
  ([`osmfile.py`](../pipeline/src/railnet_pipeline/osmfile.py)) does this: it repeats
  the update while more diffs are waiting (status 1), retries a failed update (such as
  status 3, a download problem) once, and downloads the whole file again only when it
  is missing or unreadable, or when the update keeps failing and the file's data is
  more than 90 days old (pyosmium-up-to-date refuses to update older files). Otherwise
  a failed update leaves the cached file as it is, with a warning.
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
by OSM way ID, by way `name` for linear-motor lines, or by node ID for joins, and every
entry carries a `source:` URL (an operator press release, a 配線略図.net page and the
like). An entry can set:

- `gauge`;
- `status`: `active` or `suspended`;
- `linear_motor`: on a way entry, `true` or `false` sets or clears flag linear_motor; a
  `name` entry takes `linear_motor: true` only and marks every way with that `name` tag
  or in a route relation with that name
  ([connectivity](connectivity.md#electrification-and-drive));
- `freight_only`: `true` sets flag freight_only, `false` clears it;
- `label`: a name for track that OSM leaves unnamed, used where the way's `name` would
  be on the map. A way that has a `name`, or is in a named route relation, is a problem
  in the report. A label only names track: it does not count as a name for the
  isolated-track rules ([connectivity](connectivity.md#isolated-track)). Use it only
  where a public source says what the track is, such as the works it lies in;
- `force_join`: two node IDs that are one physical join;
- `force_split`: a shared node that is not a physical join. Nothing connects at it; a
  way that passes through it stays continuous unless `split_ways` lists it
  ([connectivity](connectivity.md#segments)).

The file is a YAML list. Each entry has exactly one target and a `source:` that must be
an `http` or `https` URL; the build stops on an invalid entry, and on two entries that
set one field of a way to different values or a node that is both force-joined and
force-split. The build report lists every entry that matches nothing or changes nothing,
and such an entry fails the build: a way that is not in the extract or is not included
track (an override adds such a way only with `status`), a `name` that no included way or
its route relation has, or whose ways all have `propulsion=linear_motor` already, a
value OSM already has (for `linear_motor`, the value the tags and `name` entries already
give), a `force_join` node that no included way uses, a `force_split` node that no
included way uses or that only one way reaches without `split_ways`, a `force_split`
node without `split_ways` where every way passes through and the ways are on different
levels (already a crossing, [connectivity](connectivity.md#segments)), and a
`split_ways` way that does not pass through its node. An override that OSM has caught up
with is removed this way.

```yaml
- way: 123456789 # or a list of way IDs
  gauge: "1067;1435" # millimetres, or monorail, agt, funicular, unknown
  status: suspended # active or suspended
  linear_motor: true
  freight_only: true
  source: https://example.com/press-release
  note: optional free text
- name: [都営地下鉄大江戸線] # or one name
  linear_motor: true
  source: https://example.com/linear-metro
- nodes: [111, 222]
  force_join: true
  source: https://example.com/track-diagram
- node: 333
  force_split: true
  split_ways: [444] # optional
  source: https://example.com/track-diagram
```

The first entries name the seven linear-motor subway lines that the MLIT lists
(<https://www.mlit.go.jp/common/000219689.pdf>), by their way names read from the OSM
API on 2026-12-09; OSM also names the 汐留連絡線 (way 858821674) 都営地下鉄大江戸線, so
it is linear-motor track too, and 大江戸線 meets other track where it meets 浅草線.
Further entries are chosen from the build reports; for example, OSM tags the 1067 mm
side of the Seikan Tunnel as one passenger line, so it stays connected when freight
track is excluded until an override sets `freight_only: true` on the 1067 mm-only ways
that lead into the dual-gauge section. Flags apply to whole blocks, so the dual-gauge
ways themselves must not get the flag: that would also disable their 1435 mm side. The
expected-connectivity check for this case is unverified until then. The entries after
those come from checking the junctions between JR and other operators across Japan
against track diagrams (配線略図.net), operator pages and news reports rather than OSM
(owner, 2026-12-09): a link that OSM does not map (the 桜通線 link at 丸の内 to the
鶴舞線), track that OSM leaves a few metres short (depot tracks at 藤が丘, 八尾 and
放出), a junction that OSM draws but that is buried (甘木鉄道 at 基山), missing or wrong
gauge tags (桜通線, the 田原本線 connector), and the 肥薩線 八代–吉松 and いすみ鉄道,
which OSM tags as active although they have run no trains since 2020 and 2024. The last
entries come from checking every join between tracks with no common gauge
([gauge breaks](#gauge-breaks)). The depot and yard joins after the 放出 entry come from
checking each split-off network against track diagrams (owner, 2026-12-10): OSM stops
the track a few metres short of its line, so each is joined at the nearest node, an
estimated point.

## Validation

- [`data/expected/hokkaido-tohoku.yaml`](../data/expected/hokkaido-tohoku.yaml),
  built from the owner's 2022 table of networks updated to 2026-12-09 (留萌本線 gone,
  日高本線 苫小牧–鵡川 only, 根室本線 滝川–富良野 and 新得–根室, 北陸新幹線 to 敦賀,
  suspended sections of 津軽線 and 米坂線), is checked against every real build in the
  scheduled data build. Its checks say that named lines and stations are in one network
  (`same`), in different networks (`different`) or reach no enabled track (`absent`)
  under the default rules or the rules a check names.
  [`data/expected/kanto.yaml`](../data/expected/kanto.yaml) checks that 大江戸線 joins
  浅草線 through the 汐留連絡線 by default and is separate with `splitLinear`, and that
  the 東北本線 at 宇都宮 (DC) and 白河 (AC) are separate with `powerMode: current`.
  [`data/expected/linear-motor.yaml`](../data/expected/linear-motor.yaml) checks that
  each linear-motor line stays one network with `splitLinear`; 長堀鶴見緑地線 and 仙台's
  東西線 are `unverified: true` because their two tracks are not joined in OSM.
  [`data/expected/chubu.yaml`](../data/expected/chubu.yaml),
  [`data/expected/kinki.yaml`](../data/expected/kinki.yaml),
  [`data/expected/chugoku-shikoku.yaml`](../data/expected/chugoku-shikoku.yaml),
  [`data/expected/kyushu.yaml`](../data/expected/kyushu.yaml) and the later entries of
  `kanto.yaml` check, region by region, whether each private, third-sector or subway
  line meets JR or another operator's track; each check cites the outside source it was
  checked against, or says that none was found. A check is `unverified: true` when no
  source settles it: ja.wikipedia is the only text source, a track diagram is older than
  a rebuilt station, no source was found, or the sources and OSM disagree. The
  connections in the 2022 table that are still not verified (岩手開発鉄道 and others
  noted in the file) are `unverified: true`, and so is the JR Freight station 秋田港,
  whose nearby tracks reach no network under the default rules (owner, 2026-12-09 17:02
  UTC, 02:02 JST on 12-10: station names are not that important): they appear in the
  report but never fail the build. A `same` check also needs at least 95% of each line
  reference's enabled length in the common network, so a break inside a line fails it
  even when the line's ends share a network; pieces of the line shorter than 1 km in
  total per other network are ignored, and the longer ones are reported. Station
  references need only one of their nearby tracks in the network, since other lines
  often pass within the station radius. An `absent` check fails when a reference is not
  found at all (a misspelt name would otherwise pass), unless it sets
  `allow_missing: true`, as the checks of abolished sections do.
- A station reference is located at points, and its tracks are the tracks within
  `station_radius_m` of them. The points are the first of these that the
  reference's bbox holds for the name: the station's OSM nodes; else the centroids of
  its closed ways and multipolygons tagged `railway=station|halt` or
  `public_transport=station` (with a rail mode); else the centroids of the
  `landuse=railway` areas of that name. An area never adds a point next to a node,
  because a large station's centroid can lie near other lines. Some freight
  stations are mapped only as such an area, such as 仙台北港
  ([way 1498023093](https://www.openstreetmap.org/way/1498023093)). These points only
  find tracks for the checks: they are never drawn and never change the graph. A
  station that OSM does not name at all gives its point instead, as
  `{station: <label>, at: [lon, lat], source: <URL>}`; the `source` URL is evidence
  for the coordinates (an operator or government page, ja.wikipedia only when no such
  page gives them, and the check's `note` says so), and the point must lie in the
  reference's bbox. Without the name lookup the check still needs real track within
  the radius of the point. The first real build
  ([issue 10](https://github.com/risu729/railnet/issues/10)) found no station node for
  酒田港, 石巻港, 仙台北港 or 仙台埠頭, which is why these two ways exist. The format is
  documented in [`expected.py`](../pipeline/src/railnet_pipeline/expected.py); a Python
  reference implementation of the viewer's rules
  ([`rules.py`](../pipeline/src/railnet_pipeline/rules.py)) evaluates it.
- CI runs the pipeline on the small synthetic OSM fixtures in `tests/fixtures/` only:
  `mini.osm` with `overrides.yaml` and `expected.yaml`.
- Every build writes `work/report.md` and `work/report.json`: segment, block and link
  counts; length by kind and status; the length of track without `gauge` (split into
  inferred and unknown, with the unknown ways); `gauge` values that could not be read
  and gauge keys beyond the 32 that fit, with their ways; electrification length by
  source (tag, inferred, unknown) and by key, the unknown ways, electrification tags
  that could not be read and keys beyond the 32 that fit, with their ways, and the
  length of linear-motor track by name; the way ends joined automatically at
  turntables and within 2 m of other track
  ([connectivity](connectivity.md#automatic-joins)); the pieces of isolated track,
  hidden by default, with their name, length and longest way
  ([connectivity](connectivity.md#isolated-track)); every network under 1 km under the
  default rules (up to 200, longest first) with its gauges and where they came from,
  kinds, flags, a point and its longest ways; rail ends within 5 m of an edge of
  another track that they still do not share a node with (ways that already share a node
  are skipped; closest first); shared nodes where two ways pass through each other
  without `railway=railway_crossing`; shared nodes that ways on different levels pass
  through, treated as crossings; ways that end at a diamond crossing without a
  straight continuation; overrides that match or change nothing; the 50 longest names of
  freight-only sidings (`usage=industrial`, 専用線, and freight-only `service=siding`,
  `yard`, `spur` or `crossover`; listed under their map name, which is the line's name
  inside a line relation) with their length and networks, and the unnamed length; the 30
  longest networks under the default rules, each with its gauges and its 8 longest
  names; the expected-connectivity results; the joins between tracks with no common
  gauge ([below](#gauge-breaks)); and the per-network length difference from the
  previous build.
- Every build also writes `work/networks.json`: each network under the default rules
  with its name, length and the IDs of the OSM ways in it. The next build compares
  against it (`--previous <networks.json>`), pairing each network with the network of
  the other build that has the highest share of ways in common (shared ways over the
  union of both networks' ways), so a renamed network is still the same
  network and two networks with one name stay apart. A pair whose longer side has at
  least 20 km and whose length changes by more than 10% fails the build
  (`--min-network-km`, `--max-network-change`); a split or a merge fails through the
  smaller part, which pairs with the whole network on the other side, and a network
  of 20 km or more without any shared way pairs with nothing (0 km). A fragment
  under 1 km that appears or goes away next to a long network that is still there
  (paired with a network of its own) is ignored and not listed: a way can be in
  several networks when parts of it are in different blocks, so such a fragment pairs
  with the long network. This also lets a piece under 1 km split off or merge into a
  long network. A long network that shrinks to, or leaves only, a fragment still
  fails, as does a fragment that grows. With
  `--accept-changes` the changes are still reported but do not fail the build; this is
  how an expected large change (a new line, a fixed join) is accepted, and the
  accepted build becomes the next baseline. A failed check, comparison or override
  makes the build exit with status 1; `tiles` then refuses to write `latest.json`, and
  nothing is published.

## Gauge breaks

A gauge break is an OSM node where two ways that share no gauge join (after the
overrides and gauge inference), and no third way there shares a gauge with both. Where a
dual-gauge way parts into its two gauges, the dual-gauge way shares a gauge with each,
so that is not a break. No car runs across a break, so a break is almost always an OSM
error: two lines that cross but share a node on one level (a shared node of ways on
different levels is a crossing, [connectivity](connectivity.md#segments)), a level
crossing tagged as a switch, a wrong `gauge` tag on a siding (`1676`, `1000`, `914`, or
1435 mm in a 1067 mm station), three-rail track mapped with one gauge, or a way without
a `gauge` tag whose gauge cannot be inferred (`unknown` joins only `unknown`). A real
break is rare: a gauge changer or a bogie-exchange shed. A break at a point that an
automatic join added (a negative node ID, which changes between builds) cannot be listed
and is fixed in the overrides.

The check also counts as breaks the ends of short networks of one gauge: a node where
the rail of one gauge ends (no other way of the connection has that gauge; at a
`railway=railway_crossing` node only the ways that pass straight on count) while a way
that shares another real gauge with it goes on, when the network of that gauge, counted
as in `per` mode over all blocks, is shorter than 20 km (`SHORT_GAUGE_NETWORK_KM` in
[`graph.py`](../pipeline/src/railnet_pipeline/graph.py)). Real track like this exists,
such as a three-rail stub whose 1067 mm rail ends at a buffer stop, but a short network
of this kind is more often cut off by one way that is tagged with only one gauge of
three-rail track: 京急逗子線 at 六浦 (way 154860289) was tagged 1435 mm between
three-rail ways, which left the 1067 mm tracks of 総合車両製作所横浜事業所 in a 3.5 km
network of their own instead of the JR network. The owner pointed this out on 2026-12-10
04:12 UTC (13:12 JST) and asked at 04:19 UTC (13:19 JST) that such errors be found as a
whole. A longer network is left out: every large network has places where the rail of
one gauge ends with three-rail track, such as the dual-gauge sections of 奥羽本線, and a
large network cut in two shows up in the expected connectivity checks. A branch of the
same gauge at a cut counts as that gauge going on, so there the cut is found only at the
other end of the short network. The report marks these entries with the gauge and length
of each short network that ends there, and they are listed under `gauge_breaks` like the
others.

Every build lists the breaks in the report, with their node, point and ways. Each one
must be settled by an outside source, the same way as an override: a wrong one is
corrected in `data/overrides.yaml`, and a real one is listed under `gauge_breaks` in
[`data/expected/gauge-breaks.yaml`](../data/expected/gauge-breaks.yaml) with its node
IDs, a name and the `source`; `unverified: true` marks a break that no source settles,
such as three-rail track whose exact ways a schematic diagram does not show. A break
that is neither corrected nor listed fails the build, and so does a listed node that is
no longer a break, so a new OSM error shows up in the next build and an entry that OSM
has caught up with is removed. The owner asked on 2026-12-10 02:30 UTC (11:30 JST) that
such places be checked one by one against sources rather than left to OSM; all 77 breaks
of the build of the OSM data of 2026-12-09 21:20 UTC (06:20 JST on 12-10) were checked
that day against 配線略図.net diagrams, operator pages and news reports.

## Unverified as of 2026-12-09

OSM data could not be read from the environment the design was written in, so these
are checked on the first real build:

- the share of track without `gauge`, mostly expected on sidings;
- how rubber-tyred systems (Sapporo Municipal Subway, AGT lines) are tagged, and
  whether `rubber_tyres=yes`, `tyres=rubber` or `wheels=rubber` finds them, or overrides
  have to set `gauge: agt` (札幌市営地下鉄 is tagged `gauge=1067`, so on 2026-12-10 an
  override set its ways to `agt`);
- whether the station and line names in `data/expected/hokkaido-tohoku.yaml` match the
  OSM names (in
  [run 48355064914](https://github.com/risu729/railnet/actions/runs/48355064914) no
  blocking check failed on a missing name), and why the tracks near 秋田港 reach no
  network under the default rules (probably `railway=disused`);
- whether the centroid of the 仙台北港 area
  ([way 1498023093](https://www.openstreetmap.org/way/1498023093)) and the `at` points
  of 酒田港, 石巻港 and 仙台埠頭 lie within `station_radius_m` of their tracks, and
  whether the 仙台埠頭 point, taken from ja.wikipedia, finds the 仙台埠頭 tracks and
  not only those of 仙台港 about 0.4 km away;
- whether dual-gauge track (Seikan Tunnel, Ou Main Line) is tagged
  `gauge=1067;1435`;
- whether the Tohoku and Tokaido Shinkansen tracks are connected at Tokyo Station;
- whether these lines connect to JR tracks: Tsugaru Railway, Konan Railway, Fukushima
  Transportation, Iwate Development Railway, Akita Nairiku Jukan Railway (at Takanosu).
