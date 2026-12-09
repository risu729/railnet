import { ChevronDown } from "lucide-react";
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
  const visible = Math.min(result.count, shown);
  const item = (net: number) => (
    <li key={net}>
      <button
        type="button"
        className="network"
        aria-pressed={selected === net}
        onClick={() => onSelect(net)}
      >
        <span className="network-rank">{(net + 1).toLocaleString("ja-JP")}</span>
        <Swatch color={networkColor(net, result.lengthM[net]!)} />
        <span className="network-name">{networkName(meta, result, net)}</span>
        <span className="network-gauge">{gaugeLabels(meta, result.gauges[net]!).join("・")}</span>
        <span className="network-length">{formatKm(result.lengthM[net]!)}</span>
      </button>
    </li>
  );
  return (
    <section className="networks" aria-labelledby="networks-heading">
      <h3 id="networks-heading" className="group-title">
        長い順に {result.count.toLocaleString("ja-JP")} 個
      </h3>
      <ol className="network-list">{Array.from({ length: visible }, (_, net) => item(net))}</ol>
      {/* A selected network further down is shown on its own, without growing the list. */}
      {selected !== null && selected >= visible && selected < result.count && (
        <ol className="network-list network-list-selected" start={selected + 1}>
          {item(selected)}
        </ol>
      )}
      {visible < result.count && (
        <button type="button" className="button more" onClick={() => setShown(visible + PAGE)}>
          <ChevronDown aria-hidden="true" />
          さらに {Math.min(PAGE, result.count - visible).toLocaleString(
            "ja-JP",
          )} 個を表示（残り{" "}
          {(result.count - visible).toLocaleString("ja-JP")} 個）
        </button>
      )}
    </section>
  );
}

/** The network's colour as a short line, like a line colour on a route map. */
export function Swatch({ color }: { color: string }) {
  return <span className="swatch" style={{ background: color }} aria-hidden="true" />;
}
