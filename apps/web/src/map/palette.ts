// Network colours. The network computation picks an index into this palette for each
// network (src/networks/colors.ts): the default rules' networks take one of the
// hand-picked colours, and networks that other rules create one of all PALETTE_SIZE.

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
  "#e377c2",
  "#7cb342",
] as const;

/** Colours the networks under the default rules take: the hand-picked ones. */
export const REFERENCE_COLORS = DISTINCT.length;
/** Colours a network can take: the hand-picked ones and the first golden-angle hues. */
export const PALETTE_SIZE = 32;

/**
 * OKLab (L, a, b) of each of the PALETTE_SIZE colours, rounded to 4 places. Literal so
 * that colour distances do not depend on the engine's Math.cbrt; a test checks them.
 */
export const PALETTE_OKLAB: readonly (readonly [number, number, number])[] = [
  [0.5938, 0.2182, 0.066], // #e6194b
  [0.5492, -0.0531, -0.1118], // #1f77b4
  [0.6193, -0.1468, 0.1108], // #2ca02c
  [0.7307, 0.1143, 0.1456], // #ff7f0e
  [0.5958, 0.0807, -0.1075], // #9467bd
  [0.639, -0.1055, -0.0278], // #00a0a0
  [0.6015, 0.2171, -0.0521], // #d62f9b
  [0.5112, 0.0631, 0.0397], // #8c564b
  [0.7055, -0.0214, 0.1444], // #b8a000
  [0.4782, 0.0039, -0.1589], // #3f51b5
  [0.5995, -0.0814, 0.1107], // #6b8e23
  [0.5313, 0.2006, 0.0197], // #c2185b
  [0.6497, -0.0714, -0.1398], // #0097e6
  [0.631, 0.1504, 0.1273], // #e65100
  [0.7146, 0.1506, -0.0547], // #e377c2
  [0.7049, -0.1026, 0.1165], // #7cb342
  [0.5089, 0.1193, 0.0924], // #aa3d18
  [0.7968, -0.1716, 0.0771], // #20df87
  [0.4121, 0.1395, -0.1171], // #731386
  [0.6993, -0.0725, 0.1384], // #97aa18
  [0.6304, -0.061, -0.1395], // #208fdf
  [0.4059, 0.1454, 0.0282], // #861335
  [0.6421, -0.1663, 0.127], // #18aa18
  [0.4697, 0.0623, -0.2459], // #5820df
  [0.4954, 0.0355, 0.0933], // #865613
  [0.6639, -0.1153, -0.003], // #18aa98
  [0.6244, 0.2393, -0.1024], // #df20bf
  [0.5614, -0.1008, 0.1101], // #518613
  [0.4102, -0.0158, -0.1798], // #183caa
  [0.5833, 0.1905, 0.1045], // #df2820
  [0.5436, -0.1265, 0.0771], // #13863a
  [0.4437, 0.1273, -0.1663], // #7318aa
];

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
