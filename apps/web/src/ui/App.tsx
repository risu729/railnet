import {
  ChevronUp,
  Eye,
  Info,
  ListOrdered,
  LoaderCircle,
  RefreshCw,
  Split,
  TrainTrack,
  TriangleAlert,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { loadBuild, watchLatest, type LoadedBuild } from "../graph/load.ts";
import { loadBasemap, type Basemap } from "../map/basemap.ts";
import { TrackMap } from "../map/track-map.ts";
import { boundaryCuts, boundaryReasons } from "../networks/boundaries.ts";
import { NetworkClient, type Computed } from "../networks/client.ts";
import { encodeRulesHash, type Rules } from "../networks/rules.ts";
import { BuildInfo } from "./BuildInfo.tsx";
import { DisplayPanel } from "./DisplayPanel.tsx";
import { initialDisplay, storeDisplay, type Display } from "./display.ts";
import { NetworkList } from "./NetworkList.tsx";
import { RulePanel } from "./RulePanel.tsx";
import { SelectionPanel } from "./SelectionPanel.tsx";
import { Tabs } from "./Tabs.tsx";
import { BOUNDARY_TITLE, cutReasonLabel } from "./labels.ts";
import { initialRules, rulesFromHash, storeRules } from "./stored-rules.ts";

type Loaded = { build: LoadedBuild; basemap: Basemap };

/**
 * What the viewer picked. A click on the map picks a block and one of its networks
 * (a dual-gauge block has two); the block is shown in the panel. A pick in the list is
 * held by one block of the network, so that it follows the network when the rules
 * change, but no block is shown as clicked.
 */
interface Selection {
  block: number;
  secondary: boolean;
  from: "map" | "list";
  /** The clicked track's train protection (tile property `protection`), if any. */
  protection?: string | null;
}

/** Timings for scripts/bench-browser.ts; only in a `--mode bench` build. */
export interface BenchHook {
  map: TrackMap["map"];
  /** performance.now() when each result had all its feature state set. */
  shown: number[];
}

declare global {
  interface Window {
    railnetBench?: BenchHook;
  }
}

const NARROW = "(max-width: 720px)";

type TabKey = "rules" | "display" | "networks" | "about";

export function App() {
  const [loaded, setLoaded] = useState<Loaded>();
  const [error, setError] = useState<string>();
  const [rules, setRules] = useState<Rules>(initialRules);
  const [display, setDisplay] = useState<Display>(initialDisplay);
  const [computed, setComputed] = useState<Computed>();
  const [computing, setComputing] = useState(false);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [newBuild, setNewBuild] = useState(false);
  const [tab, setTab] = useState<TabKey>("rules");
  const mapContainer = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const trackMap = useRef<TrackMap | null>(null);
  const client = useRef<NetworkClient | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([loadBuild(), loadBasemap()])
      .then(([build, basemap]) => {
        if (!cancelled) setLoaded({ build, basemap });
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!loaded || !mapContainer.current) return;
    const { build, basemap } = loaded;
    client.current = new NetworkClient(build.graph.meta, build.bin);
    trackMap.current = new TrackMap({
      container: mapContainer.current,
      basemap,
      source: build.source,
      graph: build.graph,
      onClickBlock: (block, protection) =>
        setSelection(block === null ? null : { block, secondary: false, from: "map", protection }),
    });
    if (import.meta.env.MODE === "bench") {
      window.railnetBench = { map: trackMap.current.map, shown: [] };
    }
    const stopWatching =
      build.source.kind === "tiles"
        ? watchLatest(build.latest.build_id, () => setNewBuild(true))
        : undefined;
    return () => {
      stopWatching?.();
      client.current?.terminate();
      trackMap.current?.destroy();
      client.current = null;
      trackMap.current = null;
    };
  }, [loaded]);

  useEffect(() => {
    storeRules(rules);
    const worker = client.current;
    if (!loaded || !worker) return;
    let cancelled = false;
    setComputing(true);
    worker
      .compute(rules)
      .then((next) => {
        if (cancelled || !next) return;
        setComputed(next);
        setComputing(false);
      })
      .catch((reason: unknown) => {
        if (cancelled) return;
        setComputing(false);
        setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => {
      cancelled = true;
    };
  }, [rules, loaded]);

  // Back and forward between shared links change only the hash.
  useEffect(() => {
    const onHashChange = () => {
      const fromHash = rulesFromHash();
      if (!fromHash) return;
      setRules((current) =>
        encodeRulesHash(current) === encodeRulesHash(fromHash) ? current : fromHash,
      );
    };
    addEventListener("hashchange", onHashChange);
    return () => removeEventListener("hashchange", onHashChange);
  }, []);

  const result = computed?.result;
  const selectedNet = useMemo(() => {
    if (!result || !selection) return null;
    const { block, secondary } = selection;
    const net =
      secondary && result.secondary[block]! >= 0
        ? result.secondary[block]!
        : result.primary[block]!;
    return net >= 0 ? net : null;
  }, [result, selection]);

  useEffect(() => {
    if (!result) return;
    void trackMap.current?.show(result, selectedNet, display.showDisabled).then((complete) => {
      if (complete) window.railnetBench?.shown.push(performance.now());
    });
  }, [result, selectedNet, display.showDisabled]);

  useEffect(() => storeDisplay(display), [display]);

  // A new width lays every loaded tile out again (TrackMap.setLineWidth), so a slider
  // drag applies only the value it rests on.
  useEffect(() => {
    if (!loaded) return;
    const timer = setTimeout(() => void trackMap.current?.setLineWidth(display.lineWidth), 250);
    return () => clearTimeout(timer);
  }, [loaded, display.lineWidth]);

  useEffect(() => {
    if (!loaded) return;
    void trackMap.current?.setDimmedOpacity(display.dimmedOpacity);
  }, [loaded, display.dimmedOpacity]);

  // Boundary markers follow the rules directly: one pass over the links, no worker.
  const { showBoundaries } = display;
  useEffect(() => {
    if (!loaded) return;
    const { graph } = loaded.build;
    void trackMap.current?.showBoundaries(showBoundaries ? boundaryCuts(graph, rules) : null, {
      title: BOUNDARY_TITLE,
      reasons: (link) =>
        boundaryReasons(graph, rules, link).map((reason) => cutReasonLabel(graph.meta, reason)),
    });
  }, [loaded, rules, showBoundaries]);

  const padding = useCallback(() => {
    const narrow = matchMedia(NARROW).matches;
    const width = panel.current?.offsetWidth ?? 0;
    const height = panel.current?.offsetHeight ?? 0;
    return narrow
      ? { top: 40, right: 40, left: 40, bottom: height + 40 }
      : { top: 40, right: 60, bottom: 40, left: width + 40 };
  }, []);

  const selectNetwork = useCallback(
    (net: number) => {
      if (!result) return;
      let block = -1;
      for (let b = 0; b < result.primary.length; b++) {
        if (result.primary[b] === net || result.secondary[b] === net) {
          block = b;
          break;
        }
      }
      if (block < 0) return;
      setSelection({ block, secondary: result.primary[block] !== net, from: "list" });
      trackMap.current?.fitNetwork(net, result, padding());
    },
    [result, padding],
  );

  /** Switches between the two networks of the clicked dual-gauge block. */
  const selectOfBlock = useCallback(
    (net: number) => {
      if (!result || !selection) return;
      setSelection({ ...selection, secondary: result.secondary[selection.block] === net });
    },
    [result, selection],
  );

  const status = error
    ? { kind: "error", text: `読み込めませんでした: ${error}` }
    : !loaded
      ? { kind: "busy", text: "データを読み込んでいます…" }
      : computing
        ? { kind: "busy", text: "網を計算しています…" }
        : null;

  return (
    <div className="app">
      <div ref={mapContainer} className="map" role="region" aria-label="線路の地図" />
      <aside
        ref={panel}
        className={`panel${sheetOpen ? " open" : ""}`}
        aria-label="ルールと網の一覧"
      >
        <header className="panel-header">
          <span className="brand-mark" aria-hidden="true">
            <TrainTrack />
          </span>
          <h1>
            railnet <span>線路の繋がりマップ</span>
          </h1>
          <button
            type="button"
            className="sheet-toggle"
            aria-expanded={sheetOpen}
            aria-controls="panel-body"
            onClick={() => setSheetOpen((open) => !open)}
          >
            {sheetOpen ? "閉じる" : "ルールと一覧"}
            <ChevronUp aria-hidden="true" />
          </button>
        </header>
        <div className="status" role="status">
          {status && (
            <p className={`status-line ${status.kind}`}>
              {status.kind === "busy" ? (
                <LoaderCircle className="spin" aria-hidden="true" />
              ) : (
                <TriangleAlert aria-hidden="true" />
              )}
              {status.text}
            </p>
          )}
          {newBuild && (
            <p className="status-line update">
              <RefreshCw aria-hidden="true" />
              新しいデータが公開されました。
              <button type="button" className="text-button" onClick={() => location.reload()}>
                再読み込み
              </button>
            </p>
          )}
        </div>
        <div id="panel-body" className="panel-body">
          {loaded && result && (
            <SelectionPanel
              graph={loaded.build.graph}
              result={result}
              net={selectedNet}
              block={selection?.from === "map" ? selection.block : null}
              protection={selection?.protection ?? null}
              onSelectNetwork={selectOfBlock}
              onZoom={(net) => trackMap.current?.fitNetwork(net, result, padding())}
              onClose={() => setSelection(null)}
            />
          )}
          <Tabs<TabKey>
            label="パネルの内容"
            active={tab}
            onChange={setTab}
            tabs={[
              {
                key: "rules",
                label: "分け方",
                icon: Split,
                panel: <RulePanel rules={rules} onChange={setRules} />,
              },
              {
                key: "display",
                label: "表示",
                icon: Eye,
                panel: <DisplayPanel display={display} onChange={setDisplay} />,
              },
              {
                key: "networks",
                label: "網",
                icon: ListOrdered,
                badge: result?.count.toLocaleString("ja-JP"),
                panel:
                  loaded && result ? (
                    <NetworkList
                      meta={loaded.build.graph.meta}
                      result={result}
                      selected={selectedNet}
                      onSelect={selectNetwork}
                    />
                  ) : (
                    <p className="empty">網を計算すると、ここに長い順に並びます。</p>
                  ),
              },
              {
                key: "about",
                label: "情報",
                icon: Info,
                panel: loaded ? (
                  <BuildInfo
                    build={loaded.build}
                    elapsedMs={computed?.elapsedMs}
                    basemapAvailable={loaded.basemap.available}
                  />
                ) : (
                  <p className="empty">データを読み込むと、ここにビルドの情報が出ます。</p>
                ),
              },
            ]}
          />
        </div>
      </aside>
    </div>
  );
}
