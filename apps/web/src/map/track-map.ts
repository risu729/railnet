// The MapLibre map: basemap, the track source and layers, and network colours applied
// through feature state.

import {
  LngLatBounds,
  Map as MapLibreMap,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type FeatureIdentifier,
  type GeoJSONSourceSpecification,
  type LngLatBoundsLike,
  type GeoJSONFeature,
  type PaddingOptions,
  type VectorSourceSpecification,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// MapLibre looks for its worker next to its own module, which bundling moves; emit
// the worker as an asset and point MapLibre at it.
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import type { Graph } from "../graph/format.ts";
import type { TrackSource } from "../graph/load.ts";
import type { NetworkResult } from "../networks/compute.ts";
import { OPENFREEMAP_ATTRIBUTION, OSM_ATTRIBUTION, type Basemap } from "./basemap.ts";
import {
  DIMMED_LAYERS,
  LAYER,
  TRACK_SOURCE,
  TRACK_SOURCE_LAYER,
  selectionOpacity,
  trackLayers,
} from "./layers.ts";
import { AppliedStates, networkColors } from "./feature-state.ts";

/** Main islands of Japan. */
const JAPAN_BOUNDS: LngLatBoundsLike = [
  [127.5, 26.0],
  [146.0, 45.6],
];
/** Tiles stop at zoom 12; MapLibre overzooms them beyond (docs/connectivity.md). */
const TILE_MAX_ZOOM = 12;
/** setFeatureState calls per animation frame, to keep the page responsive. */
const STATES_PER_FRAME = 40_000;
/** Labels in Japanese from local fonts instead of downloaded glyphs. */
const IDEOGRAPH_FONTS =
  '"Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans JP", "Yu Gothic", "Meiryo", sans-serif';

setWorkerUrl(maplibreWorkerUrl);

export interface TrackMapOptions {
  container: HTMLElement;
  basemap: Basemap;
  source: TrackSource;
  graph: Graph;
  /** Called with the clicked block, or null for a click beside the tracks. */
  onClickBlock: (block: number | null) => void;
}

export class TrackMap {
  readonly map: MapLibreMap;
  private readonly sourceLayer: string | undefined;
  /** Feature state as last set, per block, to skip unchanged keys. */
  private readonly applied: AppliedStates;
  private colorsOf: NetworkResult | undefined;
  private colors: string[] = [];
  private dimmed = false;
  private generation = 0;
  private loaded: Promise<void>;

  constructor(options: TrackMapOptions) {
    const { container, basemap, source, graph } = options;
    this.sourceLayer = source.kind === "tiles" ? TRACK_SOURCE_LAYER : undefined;
    this.applied = new AppliedStates(graph.gauges);
    this.map = new MapLibreMap({
      container,
      style: basemap.style,
      bounds: JAPAN_BOUNDS,
      localIdeographFontFamily: IDEOGRAPH_FONTS,
      attributionControl: {
        compact: false,
        ...(basemap.available ? { customAttribution: OPENFREEMAP_ATTRIBUTION } : {}),
      },
      dragRotate: false,
      pitchWithRotate: false,
    });
    this.map.touchZoomRotate.disableRotation();
    this.map.addControl(new NavigationControl({ showCompass: false }));
    this.map.addControl(new ScaleControl(), "bottom-right");

    this.loaded = new Promise((resolve) => {
      this.map.once("load", () => {
        this.addTracks(source);
        resolve();
      });
    });

    this.map.on("click", (event) => {
      const [feature] = this.map.queryRenderedFeatures(event.point, { layers: [LAYER.hit] });
      options.onClickBlock(blockOf(feature));
    });
    this.map.on("mouseenter", LAYER.hit, () => {
      this.map.getCanvas().style.cursor = "pointer";
    });
    this.map.on("mouseleave", LAYER.hit, () => {
      this.map.getCanvas().style.cursor = "";
    });
  }

  private addTracks(source: TrackSource): void {
    const spec: VectorSourceSpecification | GeoJSONSourceSpecification =
      source.kind === "tiles"
        ? {
            type: "vector",
            tiles: [source.tilesUrl],
            maxzoom: TILE_MAX_ZOOM,
            promoteId: "block",
            attribution: OSM_ATTRIBUTION,
          }
        : {
            type: "geojson",
            data: source.geojsonUrl,
            promoteId: "block",
            attribution: OSM_ATTRIBUTION,
          };
    this.map.addSource(TRACK_SOURCE, spec);
    // Below the basemap's labels, so that place names stay readable.
    const firstSymbol = this.map.getStyle().layers.find((layer) => layer.type === "symbol")?.id;
    for (const layer of trackLayers(this.sourceLayer)) this.map.addLayer(layer, firstSymbol);
    if (source.kind === "sample") {
      this.map.once("idle", () =>
        this.fitLoadedFeatures(() => true, { top: 40, bottom: 40, left: 40, right: 40 }),
      );
    }
  }

  /**
   * Shows `result` with network `selected` highlighted. Feature state is set only for
   * the keys of the blocks that changed, a batch of calls per animation frame; a newer
   * call cancels the rest of an older one. Resolves with true when every state is set,
   * false when a newer call superseded this one.
   */
  async show(result: NetworkResult, selected: number | null): Promise<boolean> {
    await this.loaded;
    const generation = ++this.generation;
    const anySelected = selected !== null;
    if (anySelected !== this.dimmed) {
      // Constant opacities: changing them does not lay the tiles out again.
      for (const layer of DIMMED_LAYERS) {
        this.map.setPaintProperty(layer, "line-opacity", selectionOpacity(anySelected));
      }
      this.dimmed = anySelected;
    }
    if (this.colorsOf !== result) {
      this.colorsOf = result;
      this.colors = networkColors(result);
    }
    let calls = 0;
    for (const [block, state] of this.applied.changes(result, this.colors, selected)) {
      this.map.setFeatureState(this.target(block), state);
      if (++calls % STATES_PER_FRAME === 0) {
        await nextFrame();
        if (generation !== this.generation) return false;
      }
    }
    return true;
  }

  /**
   * Zooms to the network's lines among the loaded tiles. The graph carries no
   * geometry, so a network outside every loaded tile cannot be located.
   */
  fitNetwork(net: number, result: NetworkResult, padding: PaddingOptions): boolean {
    return this.fitLoadedFeatures(
      (block) => result.primary[block] === net || result.secondary[block] === net,
      padding,
    );
  }

  private fitLoadedFeatures(include: (block: number) => boolean, padding: PaddingOptions): boolean {
    const features = this.map.querySourceFeatures(TRACK_SOURCE, {
      ...(this.sourceLayer === undefined ? {} : { sourceLayer: this.sourceLayer }),
    });
    const bounds = new LngLatBounds();
    let found = false;
    for (const feature of features) {
      const block = blockOf(feature);
      if (block === null || !include(block)) continue;
      found = extendBounds(bounds, feature.geometry) || found;
    }
    if (found) this.map.fitBounds(bounds, { padding, maxZoom: 13, duration: 600 });
    return found;
  }

  private target(block: number): FeatureIdentifier {
    return this.sourceLayer === undefined
      ? { source: TRACK_SOURCE, id: block }
      : { source: TRACK_SOURCE, sourceLayer: this.sourceLayer, id: block };
  }

  destroy(): void {
    this.generation++;
    this.map.remove();
  }
}

function blockOf(feature: { id?: string | number | undefined } | undefined): number | null {
  const id = feature?.id;
  return typeof id === "number" && Number.isInteger(id) && id >= 0 ? id : null;
}

function extendBounds(bounds: LngLatBounds, geometry: GeoJSONFeature["geometry"]): boolean {
  if (geometry.type === "LineString") {
    for (const [lng, lat] of geometry.coordinates) bounds.extend([lng!, lat!]);
    return geometry.coordinates.length > 0;
  }
  if (geometry.type === "MultiLineString") {
    let any = false;
    for (const line of geometry.coordinates) {
      for (const [lng, lat] of line) {
        bounds.extend([lng!, lat!]);
        any = true;
      }
    }
    return any;
  }
  return false;
}

const nextFrame = (): Promise<void> =>
  new Promise((resolve) => requestAnimationFrame(() => resolve()));
