import { useId } from "react";
import {
  DEFAULT_RULES,
  GAUGE_MODES,
  INCLUDE_RULES,
  POWER_MODES,
  type GaugeMode,
  type PowerMode,
  type Rules,
} from "../networks/rules.ts";
import {
  BOUNDARIES_HINT,
  BOUNDARIES_LABEL,
  GAUGE_MODE_LABEL,
  INCLUDE_LABEL,
  POWER_MODE_LABEL,
  POWER_MODE_HINT,
  SPLIT_LINEAR_HINT,
  SPLIT_LINEAR_LABEL,
} from "./labels.ts";

interface Props {
  rules: Rules;
  onChange: (rules: Rules) => void;
  showBoundaries: boolean;
  onShowBoundaries: (show: boolean) => void;
}

export function RulePanel({ rules, onChange, showBoundaries, onShowBoundaries }: Props) {
  const selectId = useId();
  const powerId = useId();
  const powerHintId = useId();
  const hintId = useId();
  const boundariesHintId = useId();
  const isDefault = JSON.stringify(rules) === JSON.stringify(DEFAULT_RULES);
  return (
    <section className="rules" aria-labelledby={`${selectId}-heading`}>
      <h2 id={`${selectId}-heading`}>繋がりのルール</h2>
      <label className="field" htmlFor={selectId}>
        <span>軌間の扱い</span>
        <select
          id={selectId}
          value={rules.gaugeMode}
          onChange={(event) => onChange({ ...rules, gaugeMode: event.target.value as GaugeMode })}
        >
          {GAUGE_MODES.map((mode) => (
            <option key={mode} value={mode}>
              {GAUGE_MODE_LABEL[mode]}
            </option>
          ))}
        </select>
      </label>
      <fieldset>
        <legend>繋がりに含めるもの</legend>
        {INCLUDE_RULES.map((key) => (
          <label key={key} className="check">
            <input
              type="checkbox"
              checked={rules[key]}
              onChange={(event) => onChange({ ...rules, [key]: event.target.checked })}
            />
            <span>{INCLUDE_LABEL[key]}</span>
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>同じ車両が自分で走れる範囲</legend>
        <label className="field" htmlFor={powerId}>
          <span>電化</span>
          <select
            id={powerId}
            value={rules.powerMode}
            aria-describedby={powerHintId}
            onChange={(event) => onChange({ ...rules, powerMode: event.target.value as PowerMode })}
          >
            {POWER_MODES.map((mode) => (
              <option key={mode} value={mode}>
                {POWER_MODE_LABEL[mode]}
              </option>
            ))}
          </select>
        </label>
        <p id={powerHintId} className="hint">
          {POWER_MODE_HINT}
        </p>
        <label className="check">
          <input
            type="checkbox"
            checked={rules.splitLinear}
            aria-describedby={hintId}
            onChange={(event) => onChange({ ...rules, splitLinear: event.target.checked })}
          />
          <span>{SPLIT_LINEAR_LABEL}</span>
        </label>
        <p id={hintId} className="hint">
          {SPLIT_LINEAR_HINT}
        </p>
        <label className="check">
          <input
            type="checkbox"
            checked={showBoundaries}
            aria-describedby={boundariesHintId}
            onChange={(event) => onShowBoundaries(event.target.checked)}
          />
          <span>{BOUNDARIES_LABEL}</span>
        </label>
        <p id={boundariesHintId} className="hint">
          {BOUNDARIES_HINT}
        </p>
      </fieldset>
      <button
        type="button"
        className="link-button"
        disabled={isDefault}
        onClick={() => onChange({ ...DEFAULT_RULES })}
      >
        初期設定に戻す
      </button>
    </section>
  );
}
