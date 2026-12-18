import { LocateFixed, X } from "lucide-react";
import type { Graph } from "../graph/format.ts";
import { STATUS_SUSPENDED } from "../graph/format.ts";
import type { ClickedTrack } from "../map/track-map.ts";
import type { NetworkResult } from "../networks/compute.ts";
import { networkColor } from "../map/palette.ts";
import {
  flagLabels,
  formatKm,
  gaugeLabels,
  kindLabel,
  powerLabels,
  protectionLabels,
} from "./labels.ts";
import { Swatch, networkName } from "./NetworkList.tsx";

interface Props {
  graph: Graph;
  result: NetworkResult;
  net: number | null;
  block: number | null;
  /** The clicked feature's tile properties, or null. */
  track: ClickedTrack | null;
  onSelectNetwork: (net: number) => void;
  onZoom: (net: number) => void;
  onClose: () => void;
}

export function SelectionPanel({
  graph,
  result,
  net,
  block,
  track,
  onSelectNetwork,
  onZoom,
  onClose,
}: Props) {
  if (net === null && block === null) return null;
  const { meta } = graph;
  const blockNets =
    block === null ? [] : [result.primary[block]!, result.secondary[block]!].filter((n) => n >= 0);
  const color = net === null ? undefined : networkColor(result, net);
  return (
    <section
      className="selection"
      aria-labelledby="selection-heading"
      style={color === undefined ? undefined : { borderTopColor: color }}
    >
      <div className="selection-header">
        <h2 id="selection-heading">選んだ網</h2>
        <button type="button" className="icon-button" aria-label="選択を解除" onClick={onClose}>
          <X aria-hidden="true" />
        </button>
      </div>
      {/* Only the title is announced when the selection changes. */}
      <p className="selected-title" aria-live="polite">
        {net === null ? (
          "この線路はいまのルールではどの網にも入りません。"
        ) : (
          <>
            <Swatch color={color!} />
            <strong>{networkName(meta, result, net)}</strong>
          </>
        )}
      </p>
      {net !== null && (
        <div className="selected-network">
          <dl className="figures">
            <div>
              <dt>総延長</dt>
              <dd>{formatKm(result.lengthM[net]!)}</dd>
            </div>
            <div>
              <dt>長さの順位</dt>
              <dd>{(net + 1).toLocaleString("ja-JP")} 位</dd>
            </div>
            <div>
              <dt>区間の数</dt>
              <dd>{result.blocks[net]!.toLocaleString("ja-JP")}</dd>
            </div>
            <div className="figure-wide">
              <dt>軌間</dt>
              <dd>{gaugeLabels(meta, result.gauges[net]!).join("・") || "なし"}</dd>
            </div>
          </dl>
          <button type="button" className="button" onClick={() => onZoom(net)}>
            <LocateFixed aria-hidden="true" />
            この網の全体を見る
          </button>
        </div>
      )}
      {block !== null && (
        <div className="selected-block">
          <h3>押した線路</h3>
          <dl className="details">
            <dt>路線名</dt>
            {/* The way's own name: a block can span several lines that meet with the same attributes. */}
            <dd>{track?.name ?? "名称なし"}</dd>
            <dt>種別</dt>
            <dd>{kindLabel(meta.kinds[graph.kind[block]!])}</dd>
            <dt>軌間</dt>
            <dd>{gaugeLabels(meta, graph.gauges[block]!).join("・") || "なし"}</dd>
            <dt>電化</dt>
            <dd>{powerLabels(meta, graph.power[block]!).join("、") || "なし"}</dd>
            {track?.protection != null && (
              <>
                <dt>保安装置</dt>
                <dd>{protectionLabels(track.protection).join("、")}</dd>
              </>
            )}
            <dt>状態</dt>
            <dd>
              {[
                graph.status[block] === STATUS_SUSPENDED ? "休止" : "営業",
                ...flagLabels(graph.flags[block]!),
              ].join("・")}
            </dd>
            <dt>区間の長さ</dt>
            <dd>{formatKm(graph.lengthM[block]!)}</dd>
          </dl>
          {blockNets.length > 1 && (
            <div className="also-in">
              <p>この線路は軌間ごとに2つの網に入っています。</p>
              <ul>
                {blockNets.map((n) => (
                  <li key={n}>
                    <button
                      type="button"
                      className="network"
                      aria-pressed={n === net}
                      onClick={() => onSelectNetwork(n)}
                    >
                      <Swatch color={networkColor(result, n)} />
                      <span className="network-name">{networkName(meta, result, n)}</span>
                      <span className="network-gauge">
                        {gaugeLabels(meta, result.gauges[n]!).join("・")}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
