import { Triangle } from "lucide-react";
import { DISABLED_COLOR, SMALL_NETWORK_COLOR, networkColor } from "../map/palette.ts";
import { BOUNDARIES_HINT, BOUNDARIES_LABEL } from "./labels.ts";
import { Switch } from "./controls.tsx";

interface Props {
  showBoundaries: boolean;
  onShowBoundaries: (show: boolean) => void;
}

const [FIRST, SECOND, THIRD] = [0, 1, 2].map((rank) => networkColor(rank, Infinity)) as [
  string,
  string,
  string,
];

/** A short sample of a track line, drawn like the map's layers (docs/web.md, "Map"). */
function LineSample({
  color,
  color2,
  dashed = false,
  thin = false,
}: {
  color: string;
  color2?: string;
  dashed?: boolean;
  thin?: boolean;
}) {
  // Sidings are drawn at 0.4 of the normal width from zoom 8 (layers.ts).
  const width = thin ? 1.4 : 3.5;
  return (
    <svg className="line-sample" viewBox="0 0 36 12" aria-hidden="true">
      <line
        x1="2"
        y1="6"
        x2="34"
        y2="6"
        stroke={color}
        strokeWidth={width}
        strokeLinecap={dashed ? "butt" : "round"}
        strokeDasharray={dashed ? `${width * 2} ${width * 1.5}` : undefined}
      />
      {color2 !== undefined && (
        <line
          x1="2"
          y1="6"
          x2="34"
          y2="6"
          stroke={color2}
          strokeWidth={width}
          strokeDasharray={`${width * 1.5} ${width * 1.5}`}
        />
      )}
    </svg>
  );
}

/** Display choices that change no network, and the legend of the map. */
export function DisplayPanel({ showBoundaries, onShowBoundaries }: Props) {
  return (
    <div className="display">
      <section className="group" aria-labelledby="display-layers">
        <h2 id="display-layers" className="group-title">
          地図に出すもの
        </h2>
        <Switch
          icon={Triangle}
          label={BOUNDARIES_LABEL}
          hint={BOUNDARIES_HINT}
          checked={showBoundaries}
          onChange={onShowBoundaries}
        />
      </section>
      <section className="group" aria-labelledby="display-legend">
        <h2 id="display-legend" className="group-title">
          凡例
        </h2>
        <ul className="legend">
          <li>
            <span className="legend-lines">
              <LineSample color={FIRST} />
              <LineSample color={SECOND} />
              <LineSample color={THIRD} />
            </span>
            網ごとの色（長い網から順に色を分ける）
          </li>
          <li>
            <LineSample color={FIRST} dashed />
            休止区間
          </li>
          <li>
            <LineSample color={FIRST} color2={SECOND} />
            2つの網に入る線路（三線軌条など）
          </li>
          <li>
            <LineSample color={FIRST} thin />
            側線・車両基地・専用線
          </li>
          <li>
            <LineSample color={SMALL_NETWORK_COLOR} />2 km 未満の小さな網
          </li>
          <li>
            <LineSample color={DISABLED_COLOR} />
            今のルールでどの網にも入らない線路
          </li>
          <li>
            <span className="legend-marker" aria-hidden="true">
              ▲
            </span>
            同じ車両が先へ行けない境目（押すと理由が出る）
          </li>
        </ul>
      </section>
    </div>
  );
}
