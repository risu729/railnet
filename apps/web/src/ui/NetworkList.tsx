import { useState } from "react";
import type { GraphMeta } from "../graph/format.ts";
import type { NetworkResult } from "../networks/compute.ts";
import { networkColor } from "../map/palette.ts";
import { formatKm, gaugeLabels } from "./labels.ts";

const PAGE = 50;

interface Props {
  meta: GraphMeta;
  result: NetworkResult;
  selected: number | null;
  onSelect: (net: number) => void;
}

export function networkName(meta: GraphMeta, result: NetworkResult, net: number): string {
  const name = result.name[net]!;
  return name >= 0 ? (meta.names[name] ?? "名称なし") : "名称なし";
}

export function NetworkList({ meta, result, selected, onSelect }: Props) {
  const [shown, setShown] = useState(PAGE);
  const visible = Math.min(result.count, Math.max(shown, selected === null ? 0 : selected + 1));
  return (
    <section className="networks" aria-labelledby="networks-heading">
      <h2 id="networks-heading">
        網の一覧{" "}
        <span className="count">（{result.count.toLocaleString("ja-JP")} 個、長い順）</span>
      </h2>
      <ol className="network-list">
        {Array.from({ length: visible }, (_, net) => (
          <li key={net}>
            <button
              type="button"
              className="network"
              aria-pressed={selected === net}
              onClick={() => onSelect(net)}
            >
              <Swatch color={networkColor(net, result.lengthM[net]!)} />
              <span className="network-name">{networkName(meta, result, net)}</span>
              <span className="network-gauge">
                {gaugeLabels(meta, result.gauges[net]!).join("・")}
              </span>
              <span className="network-length">{formatKm(result.lengthM[net]!)}</span>
            </button>
          </li>
        ))}
      </ol>
      {visible < result.count && (
        <button type="button" className="link-button" onClick={() => setShown(visible + PAGE * 2)}>
          さらに表示（残り {(result.count - visible).toLocaleString("ja-JP")} 個）
        </button>
      )}
    </section>
  );
}

export function Swatch({ color }: { color: string }) {
  return <span className="swatch" style={{ background: color }} aria-hidden="true" />;
}
