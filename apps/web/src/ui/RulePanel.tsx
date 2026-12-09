import {
  Check,
  CirclePause,
  Container,
  Landmark,
  Link,
  Magnet,
  RotateCcw,
  Ruler,
  TramFront,
  Warehouse,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useId, useState } from "react";
import {
  DEFAULT_RULES,
  GAUGE_MODES,
  INCLUDE_RULES,
  POWER_MODES,
  type IncludeRule,
  type Rules,
} from "../networks/rules.ts";
import {
  GAUGE_MODE_LABEL,
  INCLUDE_LABEL,
  POWER_MODE_HINT,
  POWER_MODE_LABEL,
  SPLIT_LINEAR_HINT,
  SPLIT_LINEAR_LABEL,
} from "./labels.ts";
import { Choice, Switch } from "./controls.tsx";

const INCLUDE_ICON: Record<IncludeRule, LucideIcon> = {
  includeSuspended: CirclePause,
  includeFreight: Container,
  includeSidings: Warehouse,
  includeTram: TramFront,
  includeIsolated: Landmark,
};

interface Props {
  rules: Rules;
  onChange: (rules: Rules) => void;
}

/** The rules that decide where networks are cut; display choices live in DisplayPanel. */
export function RulePanel({ rules, onChange }: Props) {
  const id = useId();
  const [copied, setCopied] = useState(false);
  const isDefault = JSON.stringify(rules) === JSON.stringify(DEFAULT_RULES);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  const copyLink = () => {
    // The hash already holds the rules (stored-rules.ts).
    navigator.clipboard?.writeText(location.href).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  };

  return (
    <div className="rules">
      <section className="group" aria-labelledby={`${id}-gauge`}>
        <h3 id={`${id}-gauge`} className="group-title">
          <Ruler aria-hidden="true" />
          軌間
        </h3>
        <Choice
          name={`${id}-gauge-mode`}
          label="軌間の扱い"
          options={GAUGE_MODES.map((mode) => ({ value: mode, label: GAUGE_MODE_LABEL[mode] }))}
          value={rules.gaugeMode}
          onChange={(gaugeMode) => onChange({ ...rules, gaugeMode })}
        />
      </section>

      <section className="group" aria-labelledby={`${id}-vehicle`}>
        <h3 id={`${id}-vehicle`} className="group-title">
          <Zap aria-hidden="true" />
          同じ車両が自分で走れる範囲
        </h3>
        <Choice
          name={`${id}-power-mode`}
          label="電化"
          hint={POWER_MODE_HINT}
          options={POWER_MODES.map((mode) => ({ value: mode, label: POWER_MODE_LABEL[mode] }))}
          value={rules.powerMode}
          onChange={(powerMode) => onChange({ ...rules, powerMode })}
        />
        <Switch
          icon={Magnet}
          label={SPLIT_LINEAR_LABEL}
          hint={SPLIT_LINEAR_HINT}
          checked={rules.splitLinear}
          onChange={(splitLinear) => onChange({ ...rules, splitLinear })}
        />
      </section>

      <section className="group" aria-labelledby={`${id}-include`}>
        <h3 id={`${id}-include`} className="group-title">
          <Check aria-hidden="true" />
          網に含める線路
        </h3>
        {INCLUDE_RULES.map((key) => (
          <Switch
            key={key}
            icon={INCLUDE_ICON[key]}
            label={INCLUDE_LABEL[key]}
            checked={rules[key]}
            onChange={(checked) => onChange({ ...rules, [key]: checked })}
          />
        ))}
      </section>

      <div className="actions">
        <button
          type="button"
          className="button"
          disabled={isDefault}
          onClick={() => onChange({ ...DEFAULT_RULES })}
        >
          <RotateCcw aria-hidden="true" />
          初期設定に戻す
        </button>
        <button type="button" className="button" onClick={copyLink}>
          {copied ? <Check aria-hidden="true" /> : <Link aria-hidden="true" />}
          <span aria-live="polite">{copied ? "コピーしました" : "このルールのリンクをコピー"}</span>
        </button>
      </div>
    </div>
  );
}
