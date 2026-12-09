// Boundaries: links where the rules stop a car from running on although the track is
// joined, because the gauge, the electrification or the drive changes there
// (docs/connectivity.md, "Boundaries"). The pipeline places a point at each such
// joint in the tiles' boundary layer; the app shows the ones the current rules cut.

import { FLAG_LINEAR_MOTOR, type Graph } from "../graph/format.ts";
import { blockFilter, powerMasks } from "./compute.ts";
import type { Rules } from "./rules.ts";

export type CutReason =
  /** Gauge bitmasks (over meta.gauges) of the two blocks. */
  | { kind: "gauge"; a: number; b: number }
  /** Electrification bitmasks (over meta.powers) of the two blocks. */
  | { kind: "power"; a: number; b: number }
  /** Linear-motor track meets other track. */
  | { kind: "linear" };

/**
 * Why the rules cut link `link`, or an empty list when they let a car run on (or a
 * rule disables one of its blocks, which is not a boundary). In "per" mode any change
 * of gauges stops the cars of some gauge; in "dual" mode only a link with no gauge in
 * common does.
 */
export function boundaryReasons(
  graph: Graph,
  rules: Rules,
  link: number,
  enabled = blockFilter(graph, rules),
  power = powerMasks(graph, rules),
): CutReason[] {
  const a = graph.links[2 * link]!;
  const b = graph.links[2 * link + 1]!;
  if (!enabled(a) || !enabled(b)) return [];
  const reasons: CutReason[] = [];
  const ga = graph.gauges[a]!;
  const gb = graph.gauges[b]!;
  if ((rules.gaugeMode === "per" && ga !== gb) || (rules.gaugeMode === "dual" && (ga & gb) === 0)) {
    reasons.push({ kind: "gauge", a: ga, b: gb });
  }
  if (power !== undefined && (power[a]! & power[b]!) === 0) {
    reasons.push({ kind: "power", a: graph.power[a]!, b: graph.power[b]! });
  }
  if (rules.splitLinear && ((graph.flags[a]! ^ graph.flags[b]!) & FLAG_LINEAR_MOTOR) !== 0) {
    reasons.push({ kind: "linear" });
  }
  return reasons;
}

/** Per link, 1 when the rules cut it at a boundary (boundaryReasons is not empty). */
export function boundaryCuts(graph: Graph, rules: Rules): Uint8Array {
  const enabled = blockFilter(graph, rules);
  const power = powerMasks(graph, rules);
  const cuts = new Uint8Array(graph.nlinks);
  for (let link = 0; link < graph.nlinks; link++) {
    cuts[link] = boundaryReasons(graph, rules, link, enabled, power).length > 0 ? 1 : 0;
  }
  return cuts;
}
