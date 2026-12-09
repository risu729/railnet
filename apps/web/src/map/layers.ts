// Track layers. Colours come from feature state, which TrackMap sets per block:
//
// - `color`: the primary network's colour, or DISABLED_COLOR for a disabled block.
// - `color2`: only on blocks with more than one gauge key (tile property
//   `multi_gauge` = 1): the secondary network's colour in "per" mode, else TRANSPARENT.
// - `sel`: 1 when the selected network is the block's primary one, 2 when it is the
//   secondary one, 0 or unset otherwise.
//
// No paint property that reads feature state ever changes. MapLibre lays out every tile
// of a source again when a data-driven paint property changes, so selecting a network
// only sets `sel` on the blocks that enter or leave the selection, and dimming the rest
// changes constant opacities (selectionOpacity).

import type { ExpressionSpecification, LayerSpecification } from "maplibre-gl";
import { DISABLED_COLOR, TRANSPARENT } from "./palette.ts";

export const TRACK_SOURCE = "track";
/** The vector tile layer name (docs/connectivity.md). */
export const TRACK_SOURCE_LAYER = "track";

export const LAYER = {
  track: "track",
  suspended: "track-suspended",
  dual: "track-dual",
  selected: "track-selected",
  selectedSuspended: "track-selected-suspended",
  hit: "track-hit",
} as const;

/** The layers that the selection dims, with their opacity without and with one. */
export const DIMMED_LAYERS = [LAYER.track, LAYER.suspended, LAYER.dual] as const;
const OPACITY = 0.95;
const DIMMED_OPACITY = 0.2;

export const selectionOpacity = (anySelected: boolean): number =>
  anySelected ? DIMMED_OPACITY : OPACITY;

const color: ExpressionSpecification = ["coalesce", ["feature-state", "color"], DISABLED_COLOR];
const color2: ExpressionSpecification = ["coalesce", ["feature-state", "color2"], TRANSPARENT];
const sel: ExpressionSpecification = ["number", ["feature-state", "sel"], 0];
/** The selected network's colour on its blocks, nothing elsewhere. */
const selectedColor: ExpressionSpecification = ["match", sel, 1, color, 2, color2, TRANSPARENT];

/** flags bit 2 (siding); style expressions have no bitwise operators. */
const siding: ExpressionSpecification = [
  "==",
  ["%", ["floor", ["/", ["number", ["get", "flags"], 0], 2]], 2],
  1,
];
const suspended: ExpressionSpecification = ["==", ["get", "status"], 1];
const notSuspended: ExpressionSpecification = ["!", suspended];
const multiGauge: ExpressionSpecification = ["==", ["get", "multi_gauge"], 1];

/** Line width by zoom; sidings are thinner, and the selection is wider. */
function width(scale: number): ExpressionSpecification {
  const at = (normal: number, thin: number): ExpressionSpecification | number =>
    scale === 1 ? ["case", siding, thin, normal] : normal * scale;
  return [
    "interpolate",
    ["linear"],
    ["zoom"],
    4,
    at(1.2, 0.5),
    8,
    at(2, 0.8),
    12,
    at(3.5, 1.4),
    16,
    at(6, 2.5),
  ];
}

export function trackLayers(sourceLayer: string | undefined): LayerSpecification[] {
  const common = {
    source: TRACK_SOURCE,
    ...(sourceLayer === undefined ? {} : { "source-layer": sourceLayer }),
  };
  const solid = { "line-cap": "round", "line-join": "round" } as const;
  const dashed = { "line-join": "round" } as const;
  const base = { "line-width": width(1), "line-opacity": OPACITY };
  const highlight = { "line-color": selectedColor, "line-width": width(1.8) };
  return [
    {
      id: LAYER.track,
      type: "line",
      ...common,
      filter: notSuspended,
      layout: solid,
      paint: { "line-color": color, ...base },
    },
    {
      id: LAYER.suspended,
      type: "line",
      ...common,
      filter: suspended,
      layout: dashed,
      paint: { "line-color": color, "line-dasharray": [2, 1.5], ...base },
    },
    {
      // Multi-gauge blocks: the secondary network's colour, dashed on top.
      id: LAYER.dual,
      type: "line",
      ...common,
      filter: multiGauge,
      layout: dashed,
      paint: { "line-color": color2, "line-dasharray": [1.5, 1.5], ...base },
    },
    {
      // The selected network, drawn again on top of the dimmed layers.
      id: LAYER.selected,
      type: "line",
      ...common,
      filter: notSuspended,
      layout: solid,
      paint: highlight,
    },
    {
      id: LAYER.selectedSuspended,
      type: "line",
      ...common,
      filter: suspended,
      layout: dashed,
      paint: { ...highlight, "line-dasharray": [2, 1.5] },
    },
    {
      // Wide and invisible, so that thin lines are easy to click or tap.
      id: LAYER.hit,
      type: "line",
      ...common,
      layout: solid,
      paint: { "line-width": 14, "line-opacity": 0 },
    },
  ];
}
