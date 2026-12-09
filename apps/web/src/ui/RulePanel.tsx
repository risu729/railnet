import { useId } from "react";
import {
  DEFAULT_RULES,
  GAUGE_MODES,
  INCLUDE_RULES,
  type GaugeMode,
  type Rules,
} from "../networks/rules.ts";
import { GAUGE_MODE_LABEL, INCLUDE_LABEL } from "./labels.ts";

interface Props {
  rules: Rules;
  onChange: (rules: Rules) => void;
}

export function RulePanel({ rules, onChange }: Props) {
  const selectId = useId();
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
