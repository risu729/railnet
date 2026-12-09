import type { LucideIcon } from "lucide-react";
import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";

export interface Tab<K extends string> {
  key: K;
  label: string;
  icon: LucideIcon;
  /** A small count shown next to the label, such as the number of networks. */
  badge?: string | undefined;
  panel: ReactNode;
}

interface Props<K extends string> {
  label: string;
  tabs: readonly Tab<K>[];
  active: K;
  onChange: (key: K) => void;
}

/**
 * Tabs following the WAI-ARIA tabs pattern: arrow keys, Home and End move between
 * tabs and select them. Every panel stays mounted (hidden), so a panel keeps its state,
 * such as how far the network list was expanded.
 */
export function Tabs<K extends string>({ label, tabs, active, onChange }: Props<K>) {
  const id = useId();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    // Leave Alt+Arrow (history) and other shortcuts to the browser.
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const index = tabs.findIndex((tab) => tab.key === active);
    const next =
      event.key === "ArrowRight"
        ? (index + 1) % tabs.length
        : event.key === "ArrowLeft"
          ? (index - 1 + tabs.length) % tabs.length
          : event.key === "Home"
            ? 0
            : event.key === "End"
              ? tabs.length - 1
              : -1;
    if (next < 0) return;
    event.preventDefault();
    onChange(tabs[next]!.key);
    buttons.current[next]?.focus();
  };

  return (
    <>
      <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
        {tabs.map(({ key, label: tabLabel, icon: Icon, badge }, index) => (
          <button
            key={key}
            ref={(element) => {
              buttons.current[index] = element;
            }}
            type="button"
            role="tab"
            id={`${id}-tab-${key}`}
            className="tab"
            aria-selected={key === active}
            aria-controls={`${id}-panel-${key}`}
            tabIndex={key === active ? 0 : -1}
            onClick={() => onChange(key)}
          >
            <Icon aria-hidden="true" />
            <span>{tabLabel}</span>
            {badge !== undefined && <span className="badge">{badge}</span>}
          </button>
        ))}
      </div>
      {tabs.map(({ key, panel }) => (
        <div
          key={key}
          role="tabpanel"
          id={`${id}-panel-${key}`}
          className="tab-panel"
          aria-labelledby={`${id}-tab-${key}`}
          hidden={key !== active}
        >
          {panel}
        </div>
      ))}
    </>
  );
}
