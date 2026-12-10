import { Blend, CircleDashed, MoveHorizontal, RotateCcw, Triangle } from "lucide-react";
import { useId } from "react";
import { DISABLED_COLOR, SMALL_NETWORK_COLOR, paletteColor } from "../map/palette.ts";
import {
  DEFAULT_DISPLAY,
  DIMMED_OPACITY_RANGE,
  LINE_WIDTH_RANGE,
  isDefaultDisplay,
  type Display,
} from "./display.ts";
import {
  BOUNDARIES_HINT,
  BOUNDARIES_LABEL,
  DIMMED_OPACITY_HINT,
  DIMMED_OPACITY_LABEL,
  LINE_WIDTH_LABEL,
  SHOW_DISABLED_HINT,
  SHOW_DISABLED_LABEL,
} from "./labels.ts";
import { Range, Switch } from "./controls.tsx";

interface Props {
  display: Display;
  onChange: (display: Display) => void;
}

const percent = (value: number): string => `${Math.round(value * 100)}%`;

const [FIRST, SECOND, THIRD] = [0, 1, 2].map(paletteColor) as [string, string, string];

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
export function DisplayPanel({ display, onChange }: Props) {
  const id = useId();
  return (
    <div className="display">
      <section className="group" aria-labelledby={`${id}-layers`}>
        <h2 id={`${id}-layers`} className="group-title">
          地図に出すもの
        </h2>
        <Switch
          icon={Triangle}
          label={BOUNDARIES_LABEL}
          hint={BOUNDARIES_HINT}
          checked={display.showBoundaries}
          onChange={(showBoundaries) => onChange({ ...display, showBoundaries })}
        />
        <Switch
          icon={CircleDashed}
          label={SHOW_DISABLED_LABEL}
          hint={SHOW_DISABLED_HINT}
          checked={display.showDisabled}
          onChange={(showDisabled) => onChange({ ...display, showDisabled })}
        />
      </section>
      <section className="group" aria-labelledby={`${id}-lines`}>
        <h2 id={`${id}-lines`} className="group-title">
          線
        </h2>
        <Range
          icon={MoveHorizontal}
          label={LINE_WIDTH_LABEL}
          {...LINE_WIDTH_RANGE}
          value={display.lineWidth}
          format={percent}
          onChange={(lineWidth) => onChange({ ...display, lineWidth })}
        />
        <Range
          icon={Blend}
          label={DIMMED_OPACITY_LABEL}
          hint={DIMMED_OPACITY_HINT}
          {...DIMMED_OPACITY_RANGE}
          value={display.dimmedOpacity}
          format={percent}
          onChange={(dimmedOpacity) => onChange({ ...display, dimmedOpacity })}
        />
      </section>
      <div className="actions">
        <button
          type="button"
          className="button"
          disabled={isDefaultDisplay(display)}
          onClick={() => onChange({ ...DEFAULT_DISPLAY })}
        >
          <RotateCcw aria-hidden="true" />
          表示を初期設定に戻す
        </button>
      </div>
      <section className="group" aria-labelledby={`${id}-legend`}>
        <h2 id={`${id}-legend`} className="group-title">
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
