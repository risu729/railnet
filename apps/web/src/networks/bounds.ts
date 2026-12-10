// The extent of a network, from the per-block bounding boxes in graph.bin
// (docs/connectivity.md#graphbuild_idgraphbin). The map zooms to it when a network is picked
// from the list, wherever its tracks are and whichever tiles are loaded.

import type { Graph } from "../graph/format.ts";
import type { NetworkResult } from "./compute.ts";

/** West, south, east and north in degrees. */
export type Bounds = [number, number, number, number];

/** The box around every block of network `net`, or null when it has no block. */
export function networkBounds(graph: Graph, result: NetworkResult, net: number): Bounds | null {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  for (let b = 0; b < graph.nblocks; b++) {
    if (result.primary[b] !== net && result.secondary[b] !== net) continue;
    west = Math.min(west, graph.bbox[4 * b]!);
    south = Math.min(south, graph.bbox[4 * b + 1]!);
    east = Math.max(east, graph.bbox[4 * b + 2]!);
    north = Math.max(north, graph.bbox[4 * b + 3]!);
  }
  return west <= east ? [west, south, east, north] : null;
}
