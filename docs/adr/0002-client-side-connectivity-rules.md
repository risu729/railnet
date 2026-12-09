# ADR 0002: Connectivity rules chosen by the viewer and computed in the browser

Status: accepted (owner approved 2026-12-09 13:44 UTC (22:44 JST))
Date: 2026-12-09

## Context

Whether two tracks are "connected" depends on a choice: whether dual-gauge track joins
networks of different gauges, and whether suspended sections, freight-only lines,
sidings, tow-only connectors and tram lines count. The owner asked for these to be
switchable, including treating networks of different gauges as connected through
dual-gauge track.

## Options considered

1. Fix one rule set at build time and publish precomputed networks: simplest, but the
   viewer cannot change the rules.
2. Precompute networks for every rule combination: no client computation, but the
   output grows with every new switch, and each combination needs its own tiles or
   lookup tables.
3. Publish segments with attributes and their joins, and compute networks in the
   browser for the rules the viewer picks.

## Decision

Choose option 3, with a reduction step at build time. The pipeline merges segments
that are connected and share the same attributes (gauges, kind, status, flags) into
blocks, which every rule enables or disables as a whole, and publishes the blocks and
the links between them as a compact binary graph. The web app runs union-find over
blocks (or block and gauge pairs in `per` mode) in a Web Worker and recolours the map
through MapLibre feature state. The model, the rules and the file formats are specified
in [connectivity](../connectivity.md).

Default rules: networks per gauge, suspended sections excluded, everything else
included. Diamond crossings (`railway=railway_crossing`) never join tracks under any
rule.

## Consequences

- Adding a rule means adding an attribute or flag to the graph format and both
  implementations; the format carries a version number.
- The pipeline and the web app share a contract that both test, including the Seikan
  example.
- Whether union-find over all of Japan is fast enough in the browser is measured once
  the app exists; WebAssembly is considered only after measuring.

## Verification

- The Seikan example in [connectivity](../connectivity.md#seikan-example) is a unit
  test in both the pipeline and the web app.
- The web app's tests read a `graph.bin` produced by the pipeline from the synthetic
  fixtures.
