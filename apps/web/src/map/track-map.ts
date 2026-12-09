// The MapLibre map: basemap, the track source and layers, and network colours applied
// through feature state.

import {
  LngLatBounds,
  type AllPaintProperties,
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
import type { TrackSource } from "../graph/load.ts";
import type { NetworkResult } from "../networks/compute.ts";
import { OPENFREEMAP_ATTRIBUTION, OSM_ATTRIBUTION, type Basemap } from "./basemap.ts";
import { LAYER, TRACK_SOURCE, TRACK_SOURCE_LAYER, selectionPaint, trackLayers } from "./layers.ts";
import { DISABLED_COLOR, networkColor } from "./palette.ts";

/** Main islands of Japan. */
const JAPAN_BOUNDS: LngLatBoundsLike = [
  [127.5, 26.0],
  [146.0, 45.6],
];
/** Tiles stop at zoom 12; MapLibre overzooms them beyond (docs/connectivity.md). */
const TILE_MAX_ZOOM = 12;
/** Feature-state updates per animation frame, to keep the page responsive. */
const STATES_PER_FRAME = 40_000;
/** Labels in Japanese from local fonts instead of downloaded glyphs. */
const IDEOGRAPH_FONTS =
  '"Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans JP", "Yu Gothic", "Meiryo", sans-serif';

setWorkerUrl(maplibreWorkerUrl);

export interface TrackMapOptions {
  container: HTMLElement;
  basemap: Basemap;
  source: TrackSource;
  nblocks: number;
  /** Called with the clicked block, or null for a click beside the tracks. */
  onClickBlock: (block: number | null) => void;
}

export class TrackMap {
  readonly map: MapLibreMap;
  private readonly sourceLayer: string | undefined;
  private readonly nblocks: number;
  private readonly applied: {
    net: Int32Array;
    net2: Int32Array;
    color: (string | undefined)[];
    color2: (string | undefined)[];
  };
  private generation = 0;
  private loaded: Promise<void>;

  constructor(options: TrackMapOptions) {
    const { container, basemap, source, nblocks } = options;
    this.nblocks = nblocks;
    this.sourceLayer = source.kind === "tiles" ? TRACK_SOURCE_LAYER : undefined;
    this.applied = {
      net: new Int32Array(nblocks).fill(-2),
      net2: new Int32Array(nblocks).fill(-2),
      color: [],
      color2: [],
    };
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
   * Sets feature state for every block whose network or colour changed, a batch per
   * animation frame. A newer call cancels the batches of an older one.
   */
  async applyResult(result: NetworkResult): Promise<void> {
    await this.loaded;
    const generation = ++this.generation;
    const colors = Array.from({ length: result.count }, (_, rank) =>
      networkColor(rank, result.lengthM[rank]!),
    );
    const { applied } = this;
    let block = 0;
    while (block < this.nblocks) {
      if (generation !== this.generation) return;
      const end = Math.min(this.nblocks, block + STATES_PER_FRAME);
      for (; block < end; block++) {
        const net = result.primary[block]!;
        const net2 = result.secondary[block]!;
        const color = net >= 0 ? colors[net]! : DISABLED_COLOR;
        const color2 = net2 >= 0 ? colors[net2] : undefined;
        if (
          applied.net[block] === net &&
          applied.net2[block] === net2 &&
          applied.color[block] === color &&
          applied.color2[block] === color2
        ) {
          continue;
        }
        this.map.setFeatureState(this.target(block), {
          on: net >= 0,
          net,
          net2,
          color,
          color2: color2 ?? null,
        });
        applied.net[block] = net;
        applied.net2[block] = net2;
        applied.color[block] = color;
        applied.color2[block] = color2;
      }
      if (block < this.nblocks) await nextFrame();
    }
  }

  setSelected(net: number | null): void {
    void this.loaded.then(() => {
      for (const [layer, paint] of Object.entries(selectionPaint(net))) {
        for (const [property, value] of Object.entries(paint)) {
          this.map.setPaintProperty(layer, property as keyof AllPaintProperties, value);
        }
      }
    });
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
