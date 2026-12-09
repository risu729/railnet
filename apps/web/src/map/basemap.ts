// The OpenFreeMap Positron basemap, with a plain background when it cannot be loaded
// (offline, blocked), so that the tracks still render.

import type { StyleSpecification } from "maplibre-gl";

export const BASEMAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
export const OPENFREEMAP_ATTRIBUTION =
  '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a>';
export const OSM_ATTRIBUTION =
  '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>';

const FALLBACK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: "background", type: "background", paint: { "background-color": "#eef0f2" } }],
};

export interface Basemap {
  style: StyleSpecification;
  available: boolean;
}

export async function loadBasemap(timeoutMs = 8000): Promise<Basemap> {
  try {
    const response = await fetch(BASEMAP_STYLE_URL, { signal: AbortSignal.timeout(timeoutMs) });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const style = (await response.json()) as StyleSpecification;
    if (style.version !== 8 || !Array.isArray(style.layers)) throw new Error("not a style");
    return { style, available: true };
  } catch (error) {
    console.warn("Basemap unavailable; drawing tracks without it.", error);
    return { style: FALLBACK_STYLE, available: false };
  }
}
