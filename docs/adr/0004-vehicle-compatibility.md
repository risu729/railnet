# ADR 0004: Electrification and linear-motor track instead of tow-only connections

Status: accepted (owner approved 2026-12-09 18:55 UTC (03:55 JST on 12-10))
Date: 2026-12-10

## Context

The first rule for track that a car cannot use under its own power was the tow-only
flag: `data/overrides.yaml` marked the 汐留連絡線 (way 858821674) `tow_only`, and the
switch 牽引でしか通れない所 left it out. On 2026-12-09 18:47 UTC (03:47 JST on 12-10)
the owner asked to show instead why a car cannot pass, and to add electrification
(voltage, AC or DC) to the rules; train protection systems only if that is easy.

The tags of the 汐留 ways, read from the OSM API on 2026-12-10, show why the flag says
too little: 大江戸線 (way 858821675), the connector (way 858821674) and 浅草線 (way
843583537) are all `gauge=1435`, `electrified=contact_line`, `voltage=1500`,
`frequency=0`. Only the drive differs: 大江戸線 cars use linear motors, which need the
reaction plate between the rails, so they cannot run on 浅草線 and are towed.

Electrification is widely tagged in Japan: the API maps of 黒磯 (1500 V DC and
20 kV 50 Hz AC on the 東北本線) and 赤坂見附 (`electrified=rail`, 600 V on 銀座線 and
丸ノ内線) carry `electrified`, `voltage` and `frequency` on every way. Linear-motor
track is not tagged on these lines (`propulsion=linear_motor` exists in OSM, 181 uses
worldwide in taginfo on 2026-12-09). The MLIT page on linear metros
(<https://www.mlit.go.jp/common/000219689.pdf>) lists the seven linear-motor subway
lines in Japan.

## Options considered

1. Keep `tow_only` and add more overrides: says that a connection is special, never
   why, and needs one entry per connection.
2. Derive what a car needs from the track: gauge (already in the graph), the drive
   (linear motor or not) and the electrification, and let the viewer choose which of
   them must match for a car to run on. A connection like the 汐留連絡線 then splits
   because the drive changes, with no entry for the connection itself.
3. Add the size of the cars (loading gauge) and train protection as well: OSM has almost
   no loading gauge data, and `railway:ats` and `railway:atc` are sparse and differ by
   company, so a rule built on them would mislead.

## Decision

Option 2. The graph gets an electrification bitmask per block (graph.bin version 2) and
flag 4 changes from tow_only to linear_motor. The rules lose `includeTowOnly` and gain
`powerMode` (`any`, `current` or `system`) and `splitLinear`; both defaults keep the
networks of the earlier defaults. Linear-motor track comes from
`propulsion=linear_motor` and from `name` entries in `data/overrides.yaml` for the
seven MLIT lines; track in no passenger route relation (depots, sidings, connectors)
is linear when all its known neighbours are. The model is in
[connectivity](../connectivity.md#electrification-and-drive).

Train protection is not part of the rules; the panel shows it for a clicked track where
OSM has `railway:atc`, `railway:ats` or `railway:atacs` (the tiles' `protection`
property). The map marks the places where a car cannot go on under the current rules
([boundaries](../connectivity.md#boundaries)).

## Consequences

- Blocks split where the electrification changes, so a build has more blocks and
  links; the default networks do not change.
- A way named after one of the seven lines but not part of it, or a part of a line with
  another name, gets the wrong drive; the `same` checks in
  [`data/expected/linear-motor.yaml`](../../data/expected/linear-motor.yaml) fail when a
  line breaks into pieces under `splitLinear`.
- Missing electrification is inferred from the neighbours like a missing gauge; the
  rest is `unknown`, which joins only `unknown` when electrification matters, and the
  build report lists it.

## Verification

- The pipeline and the web app test the drive and the three power modes on
  `tests/fixtures/mini.osm` (ways 501 to 505 and 801 to 805).
- [`data/expected/kanto.yaml`](../../data/expected/kanto.yaml) checks that 大江戸線
  joins 浅草線 by default and is separate with `splitLinear`, and that 宇都宮 (DC) and
  白河 (AC) are separate with `powerMode: current`.
