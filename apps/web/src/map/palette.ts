// Network colours. The network computation picks an index into this palette for each
// network (src/networks/compute.ts, `color`): under the default rules the rank, so the
// largest networks get the most distinct colours.

import type { NetworkResult } from "../networks/compute.ts";

/** Hand-picked, mutually distinct colours that read on the light Positron basemap. */
const DISTINCT = [
  "#e6194b",
  "#1f77b4",
  "#2ca02c",
  "#ff7f0e",
  "#9467bd",
  "#00a0a0",
  "#d62f9b",
  "#8c564b",
  "#b8a000",
  "#3f51b5",
  "#6b8e23",
  "#c2185b",
  "#0097e6",
  "#e65100",
  "#5d4037",
  "#7cb342",
] as const;

/** Colour of networks too small to be told apart. */
export const SMALL_NETWORK_COLOR = "#9e9e9e";
/**
 * Colour of blocks the rules disable: light grey, and translucent through its alpha, so
 * that the track layers' opacity does not depend on feature state.
 */
export const DISABLED_COLOR = "rgba(200, 200, 200, 0.6)";
/** Feature-state colour that draws nothing. */
export const TRANSPARENT = "rgba(0, 0, 0, 0)";
/** Networks shorter than this are drawn grey. */
export const SMALL_NETWORK_M = 2_000;

const GOLDEN_ANGLE = 137.507_764;

function hslToHex(h: number, s: number, l: number): string {
  const a = s * Math.min(l, 1 - l);
  const channel = (n: number) => {
    const k = (n + h / 30) % 12;
    const value = l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1));
    return Math.round(value * 255)
      .toString(16)
      .padStart(2, "0");
  };
  return `#${channel(0)}${channel(8)}${channel(4)}`;
}

/** Colour `index` of the palette: the hand-picked ones first. */
export function paletteColor(index: number): string {
  const distinct = DISTINCT[index];
  if (distinct !== undefined) return distinct;
  // Golden-angle hues, alternating lightness, all dark enough for a light basemap.
  const i = index - DISTINCT.length;
  const hue = (i * GOLDEN_ANGLE + 15) % 360;
  const lightness = [0.38, 0.5, 0.3][i % 3]!;
  return hslToHex(hue, 0.75, lightness);
}

/** Colour of network `net` of `result`: grey when it is small. */
export const networkColor = (result: NetworkResult, net: number): string =>
  result.lengthM[net]! < SMALL_NETWORK_M ? SMALL_NETWORK_COLOR : paletteColor(result.color[net]!);
