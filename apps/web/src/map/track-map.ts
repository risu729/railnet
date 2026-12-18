// The MapLibre map: basemap, the track source and layers, and network colours applied
// through feature state.

import {
  LngLatBounds,
  Map as MapLibreMap,
  NavigationControl,
  Popup,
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
import { networkBounds } from "../networks/bounds.ts";
import type { NetworkResult } from "../networks/compute.ts";
import { OPENFREEMAP_ATTRIBUTION, OSM_ATTRIBUTION, type Basemap } from "./basemap.ts";
import {
  BOUNDARY_ICON,
  BOUNDARY_SOURCE,
  BOUNDARY_SOURCE_LAYER,
  DIMMED_LAYERS,
  LAYER,
  NORMAL_WIDTH_LAYERS,
  SELECTED_WIDTH_LAYERS,
  TRACK_SOURCE,
  TRACK_SOURCE_LAYER,
  boundaryIcon,
  boundaryLayer,
  hitWidth,
  lineWidth,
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
  /**
   * Called with the clicked block, or null for a click beside the tracks, and the
   * clicked feature's tile properties.
   */
  onClickBlock: (block: number | null, track: ClickedTrack) => void;
}

/** Tile properties of the clicked feature, which belong to its way and not its block. */
export interface ClickedTrack {
  /** The way's name (tile property `name`), or null when it has none. */
  name: string | null;
  /** The way's train protection (tile property `protection`), or null when it has none. */
  protection: string | null;
}

/** What a boundary marker's popup says: a title and the reasons. */
export interface BoundaryText {
  title: string;
  reasons: (link: number) => string[];
}

export class TrackMap {
  readonly map: MapLibreMap;
  private readonly sourceLayer: string | undefined;
  /** Feature state as last set, per block, to skip unchanged keys. */
  private readonly applied: AppliedStates;
  private readonly graph: Graph;
  private colorsOf: NetworkResult | undefined;
  private colors: string[] = [];
  private dimmed = false;
  /** Display choices (src/ui/display.ts), as last applied. */
  private dimmedOpacity = 0.2;
  private widthScale = 1;
  private showDisabled = true;
  private generation = 0;
  private loaded: Promise<void>;
  private readonly boundarySource: { source: string; sourceLayer?: string };
  /** Per link, the `cut` state as last set (0 = unset or false). */
  private readonly appliedCuts: Uint8Array;
  private boundaryText: BoundaryText | undefined;
  /**
   * One popup, closed by the map's own click handler: with closeOnClick, a click on a
   * second marker would reopen the popup and then close it again in the popup's own
   * handler, which runs after ours.
   */
  private readonly popup = new Popup({
    maxWidth: "280px",
    focusAfterOpen: false,
    closeOnClick: false,
  });

  constructor(options: TrackMapOptions) {
    const { container, basemap, source, graph } = options;
    this.sourceLayer = source.kind === "tiles" ? TRACK_SOURCE_LAYER : undefined;
    this.graph = graph;
    this.applied = new AppliedStates(graph.gauges);
    this.appliedCuts = new Uint8Array(graph.nlinks);
    this.boundarySource =
      source.kind === "tiles"
        ? { source: TRACK_SOURCE, sourceLayer: BOUNDARY_SOURCE_LAYER }
        : { source: BOUNDARY_SOURCE };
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
      const boundary = this.map
        .queryRenderedFeatures(event.point, { layers: [LAYER.boundary] })
        .find((feature) => feature.state["cut"] === true);
      if (boundary && this.boundaryText && boundary.geometry.type === "Point") {
        const [lng, lat] = boundary.geometry.coordinates;
        this.popup
          .setLngLat([lng!, lat!])
          .setDOMContent(boundaryContent(this.boundaryText, Number(boundary.id)))
          .addTo(this.map);
        return;
      }
      this.popup.remove();
      // The hit layer is drawn for every block; skip those drawn in no colour.
      const feature = this.map
        .queryRenderedFeatures(event.point, { layers: [LAYER.hit] })
        .find((candidate) => {
          const block = blockOf(candidate);
          return block !== null && !this.applied.hidden(block);
        });
      options.onClickBlock(blockOf(feature), {
        name: stringProperty(feature, "name"),
        protection: stringProperty(feature, "protection"),
      });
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
            promoteId: { [TRACK_SOURCE_LAYER]: "block", [BOUNDARY_SOURCE_LAYER]: "link" },
            attribution: OSM_ATTRIBUTION,
          }
        : {
            type: "geojson",
            data: source.geojsonUrl,
            promoteId: "block",
            attribution: OSM_ATTRIBUTION,
          };
    this.map.addSource(TRACK_SOURCE, spec);
    if (source.kind === "sample") {
      this.map.addSource(BOUNDARY_SOURCE, {
        type: "geojson",
        data: source.boundariesUrl,
        promoteId: "link",
      });
    }
    // Below the basemap's labels, so that place names stay readable.
    const firstSymbol = this.map.getStyle().layers.find((layer) => layer.type === "symbol")?.id;
    for (const layer of trackLayers(this.sourceLayer, this.widthScale)) {
      this.map.addLayer(layer, firstSymbol);
    }
    // Markers go above the labels: they are few, and a hidden one would not be found.
    this.map.addImage(BOUNDARY_ICON, boundaryIcon(), { pixelRatio: 2 });
    this.map.addLayer(boundaryLayer(this.boundarySource.source, this.boundarySource.sourceLayer));
    if (source.kind === "sample") {
      this.map.once("idle", () =>
        this.fitLoadedFeatures({ top: 40, bottom: 40, left: 40, right: 40 }),
      );
    }
  }

  /**
   * Shows `result` with network `selected` highlighted. Feature state is set only for
   * the keys of the blocks that changed, a batch of calls per animation frame; a newer
   * call cancels the rest of an older one. Resolves with true when every state is set,
   * false when a newer call superseded this one.
   */
  async show(
    result: NetworkResult,
    selected: number | null,
    showDisabled = this.showDisabled,
  ): Promise<boolean> {
    await this.loaded;
    const generation = ++this.generation;
    const anySelected = selected !== null;
    if (anySelected !== this.dimmed) {
      this.dimmed = anySelected;
      this.applyOpacity();
    }
    this.showDisabled = showDisabled;
    if (this.colorsOf !== result) {
      this.colorsOf = result;
      this.colors = networkColors(result);
    }
    let calls = 0;
    const changes = this.applied.changes(result, this.colors, selected, showDisabled);
    for (const [block, state] of changes) {
      this.map.setFeatureState(this.target(block), state);
      if (++calls % STATES_PER_FRAME === 0) {
        await nextFrame();
        if (generation !== this.generation) return false;
      }
    }
    return true;
  }

  /** Sets the opacity of the other tracks while a network is selected. */
  async setDimmedOpacity(opacity: number): Promise<void> {
    await this.loaded;
    if (opacity === this.dimmedOpacity) return;
    this.dimmedOpacity = opacity;
    if (this.dimmed) this.applyOpacity();
  }

  /**
   * Sets the line width as a multiple of the default widths. The width reads the
   * `flags` property, so MapLibre lays the loaded tiles out again; it does not read
   * feature state, so the colours stay.
   */
  async setLineWidth(scale: number): Promise<void> {
    await this.loaded;
    if (scale === this.widthScale) return;
    this.widthScale = scale;
    for (const layer of NORMAL_WIDTH_LAYERS) {
      this.map.setPaintProperty(layer, "line-width", lineWidth(scale));
    }
    for (const layer of SELECTED_WIDTH_LAYERS) {
      this.map.setPaintProperty(layer, "line-width", lineWidth(scale, true));
    }
    this.map.setPaintProperty(LAYER.hit, "line-width", hitWidth(scale));
  }

  /** Constant opacities: changing them does not lay the tiles out again. */
  private applyOpacity(): void {
    const opacity = selectionOpacity(this.dimmed, this.dimmedOpacity);
    for (const layer of DIMMED_LAYERS) this.map.setPaintProperty(layer, "line-opacity", opacity);
  }

  /**
   * Shows the boundary markers of the links with `cuts[link]` = 1, or none when `cuts`
   * is null. Feature state is set only for links that changed.
   */
  async showBoundaries(cuts: Uint8Array | null, text: BoundaryText): Promise<void> {
    await this.loaded;
    this.boundaryText = text;
    this.popup.remove();
    this.map.setLayoutProperty(LAYER.boundary, "visibility", cuts ? "visible" : "none");
    if (!cuts) return;
    for (let link = 0; link < cuts.length; link++) {
      const cut = cuts[link]!;
      if (this.appliedCuts[link] === cut) continue;
      this.appliedCuts[link] = cut;
      this.map.setFeatureState({ ...this.boundarySource, id: link }, { cut: cut === 1 });
    }
  }

  /**
   * Zooms to the network's extent, from the per-block bounding boxes of the graph, so
   * that a short network far from the view is found too.
   */
  fitNetwork(net: number, result: NetworkResult, padding: PaddingOptions): boolean {
    const bounds = networkBounds(this.graph, result, net);
    if (bounds === null) return false;
    this.map.fitBounds(bounds, { padding, maxZoom: 15, duration: 600 });
    return true;
  }

  /** Zooms to every loaded track feature; used for the development sample at start-up. */
  private fitLoadedFeatures(padding: PaddingOptions): boolean {
    const features = this.map.querySourceFeatures(
      TRACK_SOURCE,
      this.sourceLayer === undefined ? {} : { sourceLayer: this.sourceLayer },
    );
    const bounds = new LngLatBounds();
    let found = false;
    for (const feature of features) {
      const block = blockOf(feature);
      if (block === null) continue;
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

function boundaryContent(text: BoundaryText, link: number): HTMLElement {
  const content = document.createElement("div");
  content.className = "boundary-popup";
  const title = document.createElement("strong");
  title.textContent = text.title;
  const list = document.createElement("ul");
  for (const reason of text.reasons(link)) {
    const item = document.createElement("li");
    item.textContent = reason;
    list.append(item);
  }
  content.append(title, list);
  return content;
}

function blockOf(feature: { id?: string | number | undefined } | undefined): number | null {
  const id = feature?.id;
  return typeof id === "number" && Number.isInteger(id) && id >= 0 ? id : null;
}

/** A non-empty string tile property of the feature, or null. */
function stringProperty(
  feature: { properties: Record<string, unknown> } | undefined,
  key: string,
): string | null {
  const value = feature?.properties[key];
  return typeof value === "string" && value !== "" ? value : null;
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
