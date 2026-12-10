# Documentation

| Document | Purpose |
| --- | --- |
| [Connectivity](connectivity.md) | Segments, blocks, links, rules and the graph files the pipeline publishes |
| [Data](data.md) | Data sources, licences, overrides and validation |
| [Development](development.md) | Layout, tools, local checks and dependency updates |
| [Web app](web.md) | The web app: data loading, network computation, map, interface and hosting |
| [Delivery](delivery.md) | GitHub Actions, deployment status and merging |

Documents describe implemented behavior or explicitly label pending work. Keep changes
to the code or configuration and its owning document together.

## Decisions

Architecture decision records live in [`adr/`](adr/):

- [ADR 0001](adr/0001-data-source-openstreetmap.md): OpenStreetMap as the track data
  source.
- [ADR 0002](adr/0002-client-side-connectivity-rules.md): connectivity rules chosen by
  the viewer and computed in the browser.
- [ADR 0003](adr/0003-static-tiles-on-workers-assets.md): static vector tiles served as
  Cloudflare Workers static assets.
- [ADR 0004](adr/0004-vehicle-compatibility.md): electrification and linear-motor track
  instead of tow-only connections.

Smaller owner decisions:

- 2026-12-09 13:44 UTC (22:44 JST): the owner approved the design: OpenStreetMap data,
  a Python pipeline with pyosmium, tippecanoe tiles, a Vite, React and TypeScript web
  app with `maplibre-gl`, and Cloudflare Workers static assets. Default rules: networks
  per gauge, suspended sections excluded, everything else (freight lines, sidings,
  tow-only connectors, tram lines) included.
- 2026-12-09 17:02 UTC (02:02 JST on 12-10): asked whether a failing station reference
  may stop blocking publication, the owner said station names are not that important.
  Applied only to the station reference 秋田港, split into its own
  `unverified` check in
  [`data/expected/hokkaido-tohoku.yaml`](../data/expected/hokkaido-tohoku.yaml).
- 2026-12-09 18:28 UTC (03:28 JST on 12-10): the owner chose to ignore fragments under
  1 km in the comparison with the previous build: a fragment under 1 km that appears
  or goes away next to a long network that is still there no longer fails the build
  ([data](data.md#validation)).
- 2026-12-09 18:55 UTC (03:55 JST on 12-10): the owner approved replacing the tow-only
  switch with the reasons a car cannot run on: electrification in three levels
  (`powerMode`, default `any`) and linear-motor track (`splitLinear`, default off), map
  markers where a car cannot go on, and train protection shown only where OSM has it,
  never as a rule ([ADR 0004](adr/0004-vehicle-compatibility.md)). The markers show only
  the boundaries the current rules cut ([connectivity](connectivity.md#boundaries)); the
  panel shows train protection for a clicked track from the tiles' `protection`
  property.
- 2026-12-09 19:17 UTC (04:17 JST on 12-10): to remove the small fragments on the map,
  the owner approved joining the tracks that end on a turntable or traverser and the
  dangling way ends within 2 m of other track on the same level
  ([connectivity](connectivity.md#automatic-joins)), and hiding by default the track
  that reaches no route relation and no main, branch, industrial, freight or military
  track.
- 2026-12-09 19:32 UTC (04:32 JST on 12-10): the owner pointed out that 桜通線 has a
  link to another line and asked that connections be checked against outside sources
  even where OSM does not show them. The junctions between JR and other operators are
  now checked region by region against track diagrams, operator pages and news reports
  ([data](data.md#validation)), and where OSM disagrees with them an override fixes it
  ([overrides](data.md#overrides)).
- 2026-12-09 20:23 UTC (05:23 JST on 12-10): the owner asked that the networks under
  1 km, which are mostly wrong, be checked and left out "not all by distance". All 119
  were checked: rails of lines left elsewhere, stubs with another gauge than their line,
  track reached only through a suspended section, and track that reaches no line. The
  isolated flag now covers all four by rule, without a length limit
  ([connectivity](connectivity.md#isolated-track)). At 2026-12-09 20:53 UTC (05:53 JST
  on 12-10) the owner chose to keep a private railway that joins no other track (such
  as a steelworks' network) as a network, as before.
- 2026-12-09 21:27 UTC (06:27 JST on 12-10): the owner asked to split 甘木鉄道 from JR
  at 基山, where OSM joins them but the 甘木鉄道 track ends at a buffer stop and the
  rails beyond are buried in gravel ([overrides](data.md#overrides)).
- 2026-12-09 22:04 UTC (07:04 JST on 12-10): the owner asked that the depot tracks of
  あおなみ線, which meet only at an unmapped traverser and are tagged as private
  sidings, be left out, and that the remaining unnamed networks be named where public
  information says what they are. A private railway that joins no other track now needs
  a switch, or a way that is not `service` track or has a name, to be a network
  ([connectivity](connectivity.md#isolated-track)); a way override can give unnamed
  track a `label` ([overrides](data.md#overrides)).
- 2026-12-10 02:27 UTC (11:27 JST): the owner said that the 京都鉄道博物館's
  SLスチーム号 should not be hidden, and at 02:28 UTC (11:28 JST) asked why funiculars
  were not on the map. Funiculars (`railway=funicular`) are now included as kind
  `funicular`, and a funicular with an `operator` or a named heritage railway
  (`railway:preserved=yes` or `railway=preserved`) counts as running track for the
  isolated-track rules, so it is a network of its own; a museum's unnamed display track
  stays isolated ([connectivity](connectivity.md#isolated-track)). A first build that
  also counted every funicular and `usage=tourism` track showed amusement park rides
  (こども汽車, 子供汽車) and inclines with no operator as networks, so at 03:20 UTC
  (12:20 JST) those were left isolated.
- 2026-12-10 02:30 UTC (11:30 JST): the owner asked that each place where a network
  splits or a gauge differs be checked against sources, not left to OSM, and named five:
  名古屋工場 (its yard shares no node with the JR track; joined at an estimated point),
  郡上八幡 (a siding tagged 1435 mm), 札幌市営地下鉄 (the 東西線-東豊線 connector is not
  in OSM; joined), ブルーライン at 湘南台 (shares a node with 相鉄いずみ野線 on another
  level; split) and 札沼線. At 02:40 UTC (11:40 JST) the owner chose to leave abolished
  sections whose rails remain off the map: disused track with an `end_date` is no
  longer included ([connectivity](connectivity.md#included-osm-ways)).
- 2026-12-10 02:40 UTC (11:40 JST): the owner chose to remove gauge mode `any`. Track of
  different gauges carries no train across a join without dual-gauge track, and the
  joins `any` added were such places, many of them OSM errors (ブルーライン and
  相鉄いずみ野線 at 湘南台). At 02:46 UTC (11:46 JST) the owner said old links need no
  compatibility, so the hash readers for older forms are gone too
  ([web app](web.md#interface)).
- 2026-12-10 04:10 UTC (13:10 JST): asked whether ways on different levels that share a
  node should join, the owner agreed that they should not: where two ways on different
  `layer` values, one on a bridge or in a tunnel and the other not, both pass through a
  shared node, the node is treated as a diamond crossing
  ([connectivity](connectivity.md#segments)). Such nodes had been cut one by one with
  `force_split` overrides, such as 東北新幹線 over 東北本線 south of 宇都宮. A first
  version that also counted a way ending at such a node matched 1280 nodes in the build
  of the OSM data of 2026-12-09 21:20 UTC and cut subway lines from their sidings and
  connecting tracks, whose levels are often tagged differently, so only ways that pass
  through count. A second one still cut the subway junctions at 丸の内 (名古屋), in
  札幌 and at 鶴見緑地 (大阪), and 関西電力黒部専用鉄道 in its tunnels, where ways in
  tunnels differ only in `layer`, so ways that are both in tunnels or both on bridges
  count as one level.
- 2026-12-10 04:15 UTC (13:15 JST): the owner asked whether the include switches
  (網に含める線路) belong in the 表示 tab, and for line widths to be adjustable there.
  The include switches disable blocks in the network computation (`blockFilter` in
  `apps/web/src/networks/compute.ts`), so turning one off can split a network; at 04:19
  UTC (13:19 JST) the owner chose to keep them in 分け方 and to add display choices to
  表示 instead: hiding the grey track no network takes, the line width and the opacity
  of the other tracks while a network is selected ([web app](web.md#interface)).
- 2026-12-10 05:44 UTC (14:44 JST): asked whether the amusement park rides and the
  inclines with no operator that the first build of 02:27 showed should be on the map,
  the owner chose to show them all. Every funicular and every named track with
  `usage=tourism`, `railway:preserved=yes` or `railway=preserved` counts as running
  track for the isolated-track rules again; `service` track and unnamed heritage or
  tourist track do not count this way ([connectivity](connectivity.md#isolated-track)).
- 2026-12-10 05:45 UTC (14:45 JST): the owner said the 豊橋 depot being a separate
  network looked wrong and asked that each split-off network be checked one by one.
  豊橋運輸区's lead track stops 2.7 m short of the 飯田線 in OSM, beyond the 2 m
  automatic join, though 配線略図.net draws it joined. Isolated track of at least 0.3 km
  within 30 m of a network was measured, and the 26 places that a track diagram (熊本:
  ja.wikipedia) shows joined are now joined at the nearest node, an estimated point
  ([overrides](data.md#overrides)). Networks of the same gauge that come within 100 m of
  another network and that no check covered were read against diagrams too; those the
  diagrams draw apart (世田谷線 and 京王線, 叡山電鉄 and 京阪, 阪堺 上町線, 熊本市電,
  門司港レトロ観光線) are `different` checks marked `unverified`
  ([validation](data.md#validation)).
