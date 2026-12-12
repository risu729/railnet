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
/** The boundary points: a layer of the track tiles, or a GeoJSON source of its own. */
export const BOUNDARY_SOURCE_LAYER = "boundary";
export const BOUNDARY_SOURCE = "boundary";
export const BOUNDARY_ICON = "boundary";
/** Boundary markers appear from this zoom; below it they would hide the lines. */
export const BOUNDARY_MIN_ZOOM = 9;

export const LAYER = {
  track: "track",
  suspended: "track-suspended",
  dual: "track-dual",
  selected: "track-selected",
  selectedSuspended: "track-selected-suspended",
  hit: "track-hit",
  boundary: "boundary",
} as const;

/** The layers that the selection dims, with their opacity without and with one. */
export const DIMMED_LAYERS = [LAYER.track, LAYER.suspended, LAYER.dual] as const;
/** The layers drawn at the normal width, and those drawn wider for the selection. */
export const NORMAL_WIDTH_LAYERS = [LAYER.track, LAYER.suspended, LAYER.dual] as const;
export const SELECTED_WIDTH_LAYERS = [LAYER.selected, LAYER.selectedSuspended] as const;
const OPACITY = 0.95;
/** How much wider the selected network is drawn. */
const SELECTED_SCALE = 1.8;
/**
 * The click layer's width: 14 px, wider than the widest drawn line (6 px at zoom 16,
 * times SELECTED_SCALE) at the default width, and scaled with wider lines.
 */
export const hitWidth = (scale: number): number => 14 * Math.max(1, scale);

/** The dimmed layers' opacity: `dimmed` (a display choice) while a network is selected. */
export const selectionOpacity = (anySelected: boolean, dimmed: number): number =>
  anySelected ? dimmed : OPACITY;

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

/**
 * Line width by zoom, times `scale` (the display choice 線の太さ). Sidings are thinner;
 * the selection is wider and drawn at one width.
 */
export function lineWidth(scale: number, selected = false): ExpressionSpecification {
  const at = (normal: number, thin: number): ExpressionSpecification | number =>
    selected ? normal * SELECTED_SCALE * scale : ["case", siding, thin * scale, normal * scale];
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

export function trackLayers(sourceLayer: string | undefined, widthScale = 1): LayerSpecification[] {
  const common = {
    source: TRACK_SOURCE,
    ...(sourceLayer === undefined ? {} : { "source-layer": sourceLayer }),
  };
  const solid = { "line-cap": "round", "line-join": "round" } as const;
  const dashed = { "line-join": "round" } as const;
  const base = { "line-width": lineWidth(widthScale), "line-opacity": OPACITY };
  const highlight = { "line-color": selectedColor, "line-width": lineWidth(widthScale, true) };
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
      paint: { "line-width": hitWidth(widthScale), "line-opacity": 0 },
    },
  ];
}

/**
 * The boundary markers. Every point is in the layer; feature state `cut` (true where
 * the rules cut the link, see networks/boundaries.ts) makes it visible, so changing
 * the rules lays out no tile again. Hidden markers still answer queries: a click
 * handler checks the state.
 */
export function boundaryLayer(source: string, sourceLayer: string | undefined): LayerSpecification {
  return {
    id: LAYER.boundary,
    type: "symbol",
    source,
    ...(sourceLayer === undefined ? {} : { "source-layer": sourceLayer }),
    minzoom: BOUNDARY_MIN_ZOOM,
    layout: {
      "icon-image": BOUNDARY_ICON,
      "icon-size": ["interpolate", ["linear"], ["zoom"], BOUNDARY_MIN_ZOOM, 0.9, 14, 1.2],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
    paint: {
      "icon-opacity": ["case", ["boolean", ["feature-state", "cut"], false], 1, 0],
    },
  };
}

/** A triangle (▲) with a white outline, as raw RGBA pixels for map.addImage. */
export function boundaryIcon(size = 36): { width: number; height: number; data: Uint8Array } {
  const data = new Uint8Array(size * size * 4);
  const outline = size * 0.09;
  // Distance from (x, y) to the inside of the triangle with apex (size/2, top) and base
  // corners at the bottom; negative inside.
  const top = size * 0.08;
  const bottom = size * 0.92;
  const half = (bottom - top) / Math.sqrt(3);
  const edges = [
    [size / 2, top, size / 2 + half, bottom],
    [size / 2 + half, bottom, size / 2 - half, bottom],
    [size / 2 - half, bottom, size / 2, top],
  ] as const;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let distance = -Infinity;
      for (const [x1, y1, x2, y2] of edges) {
        const length = Math.hypot(x2 - x1, y2 - y1);
        // Signed distance to the edge line, negative on the triangle's side.
        const d = ((x + 0.5 - x1) * (y2 - y1) - (y + 0.5 - y1) * (x2 - x1)) / length;
        distance = Math.max(distance, d);
      }
      const i = 4 * (y * size + x);
      if (distance <= -outline) {
        data.set([32, 33, 36, 255], i);
      } else if (distance <= 0) {
        data.set([255, 255, 255, 255], i);
      } else if (distance < 1) {
        data.set([255, 255, 255, Math.round(255 * (1 - distance))], i);
      }
    }
  }
  return { width: size, height: size, data };
}
