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
  const hintId = useId();
  return (
    <label className="switch-row">
      <Icon className="row-icon" aria-hidden="true" />
      <span className="row-text">
        <span className="row-label">{label}</span>
        {hint !== undefined && (
          <span id={hintId} className="hint">
            {hint}
          </span>
        )}
      </span>
      <input
        type="checkbox"
        role="switch"
        className="switch"
        checked={checked}
        aria-describedby={hint === undefined ? undefined : hintId}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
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
