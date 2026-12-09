// Track layers. Colours come from feature state, which TrackMap sets per block after
// every computation: `color` and `net` (primary network), `color2` and `net2`
// (secondary network of a dual-gauge block in "per" mode), `on` (enabled by the rules).

import type {
  DataDrivenPropertyValueSpecification,
  ExpressionSpecification,
  LayerSpecification,
} from "maplibre-gl";
import { DISABLED_COLOR } from "./palette.ts";

export const TRACK_SOURCE = "track";
/** The vector tile layer name (docs/connectivity.md). */
export const TRACK_SOURCE_LAYER = "track";

export const LAYER = {
  track: "track",
  suspended: "track-suspended",
  dual: "track-dual",
  hit: "track-hit",
} as const;

const enabled: ExpressionSpecification = ["boolean", ["feature-state", "on"], false];
const netIs = (net: number): ExpressionSpecification => [
  "any",
  ["==", ["number", ["feature-state", "net"], -1], net],
  ["==", ["number", ["feature-state", "net2"], -1], net],
];
/** flags bit 2 (siding); style expressions have no bitwise operators. */
const siding: ExpressionSpecification = [
  "==",
  ["%", ["floor", ["/", ["number", ["get", "flags"], 0], 2]], 2],
  1,
];
const hasSecondary: ExpressionSpecification = [">=", ["number", ["feature-state", "net2"], -1], 0];

/** Line width by zoom: sidings thinner, the selected network wider. */
function width(selected: number | null): ExpressionSpecification {
  const at = (normal: number, thin: number): ExpressionSpecification =>
    selected === null
      ? ["case", siding, thin, normal]
      : ["case", netIs(selected), normal * 1.8, siding, thin, normal];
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

function opacity(selected: number | null): ExpressionSpecification {
  return selected === null ? ["case", enabled, 0.95, 0.55] : ["case", netIs(selected), 1, 0.18];
}

/** Paint properties that depend on the selected network, per layer. */
export function selectionPaint(
  selected: number | null,
): Record<string, Record<string, DataDrivenPropertyValueSpecification<number>>> {
  return {
    [LAYER.track]: { "line-width": width(selected), "line-opacity": opacity(selected) },
    [LAYER.suspended]: { "line-width": width(selected), "line-opacity": opacity(selected) },
    [LAYER.dual]: {
      "line-width": width(selected),
      "line-opacity": ["case", hasSecondary, opacity(selected), 0],
    },
  };
}

export function trackLayers(sourceLayer: string | undefined): LayerSpecification[] {
  const common = {
    source: TRACK_SOURCE,
    ...(sourceLayer === undefined ? {} : { "source-layer": sourceLayer }),
  };
  const lineLayout = { "line-cap": "round", "line-join": "round" } as const;
  const color: ExpressionSpecification = ["coalesce", ["feature-state", "color"], DISABLED_COLOR];
  const paint = selectionPaint(null);
  return [
    {
      id: LAYER.track,
      type: "line",
      ...common,
      filter: ["!=", ["get", "status"], 1],
      layout: lineLayout,
      paint: { "line-color": color, ...paint[LAYER.track] },
    },
    {
      id: LAYER.suspended,
      type: "line",
      ...common,
      filter: ["==", ["get", "status"], 1],
      layout: { "line-join": "round" },
      paint: { "line-color": color, "line-dasharray": [2, 1.5], ...paint[LAYER.suspended] },
    },
    {
      // Dual-gauge blocks in "per" mode: the second network's colour, dashed on top.
      id: LAYER.dual,
      type: "line",
      ...common,
      layout: { "line-join": "round" },
      paint: {
        "line-color": ["coalesce", ["feature-state", "color2"], DISABLED_COLOR],
        "line-dasharray": [1.5, 1.5],
        ...paint[LAYER.dual],
      },
    },
    {
      // Wide and invisible, so that thin lines are easy to click or tap.
      id: LAYER.hit,
      type: "line",
      ...common,
      layout: lineLayout,
      paint: { "line-width": 14, "line-opacity": 0 },
    },
  ];
}
