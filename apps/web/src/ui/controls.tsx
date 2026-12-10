// Shared form controls: a switch row and a group of radio options.

import type { LucideIcon } from "lucide-react";
import { useId } from "react";

interface SwitchProps {
  icon: LucideIcon;
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** A checkbox drawn as a switch, with an icon, a label and an optional hint. */
export function Switch({ icon: Icon, label, hint, checked, onChange }: SwitchProps) {
  const id = useId();
  // The hint is outside the label, so that it is the switch's description, not its name.
  return (
    <div className="switch-row">
      <Icon className="row-icon" aria-hidden="true" />
      <span className="row-text">
        <label htmlFor={id} className="row-label">
          {label}
        </label>
        {hint !== undefined && (
          <span id={`${id}-hint`} className="hint">
            {hint}
          </span>
        )}
      </span>
      <input
        id={id}
        type="checkbox"
        role="switch"
        className="switch"
        checked={checked}
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        onChange={(event) => onChange(event.target.checked)}
      />
    </div>
  );
}

interface ChoiceProps<T extends string> {
  name: string;
  label: string;
  hint?: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}

/** One choice out of a few, as a list of radio options. */
export function Choice<T extends string>({
  name,
  label,
  hint,
  options,
  value,
  onChange,
}: ChoiceProps<T>) {
  const hintId = useId();
  return (
    <fieldset className="choice" aria-describedby={hint === undefined ? undefined : hintId}>
      <legend className="choice-label">{label}</legend>
      <div className="choice-options">
        {options.map((option) => (
          <label key={option.value} className="choice-option">
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={option.value === value}
              onChange={() => onChange(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
      {hint !== undefined && (
        <p id={hintId} className="hint">
          {hint}
        </p>
      )}
    </fieldset>
  );
}

interface RangeProps {
  icon: LucideIcon;
  label: string;
  hint?: string;
  min: number;
  max: number;
  step: number;
  value: number;
  /** The value as shown next to the label, such as 150%. */
  format: (value: number) => string;
  onChange: (value: number) => void;
}

/** A slider row, with an icon, a label, the current value and an optional hint. */
export function Range({
  icon: Icon,
  label,
  hint,
  min,
  max,
  step,
  value,
  format,
  onChange,
}: RangeProps) {
  const id = useId();
  const text = format(value);
  return (
    <div className="range-row">
      <Icon className="row-icon" aria-hidden="true" />
      <span className="row-text">
        <span className="range-head">
          <label htmlFor={id} className="row-label">
            {label}
          </label>
          {/* Not an <output>: that is a live region, and aria-valuetext already says it. */}
          <span className="range-value" aria-hidden="true">
            {text}
          </span>
        </span>
        <input
          id={id}
          type="range"
          className="range"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-valuetext={text}
          aria-describedby={hint === undefined ? undefined : `${id}-hint`}
          onChange={(event) => onChange(Number(event.target.value))}
        />
        {hint !== undefined && (
          <span id={`${id}-hint`} className="hint">
            {hint}
          </span>
        )}
      </span>
    </div>
  );
}
