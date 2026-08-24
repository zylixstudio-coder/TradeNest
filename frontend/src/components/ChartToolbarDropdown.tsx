import { ChevronDown } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

export type ChartDropdownOption<T extends string = string> = {
  value: T;
  label: string;
  icon?: ReactNode;
  disabled?: boolean;
  hint?: string;
};

export type ChartDropdownGroup<T extends string = string> = {
  title: string;
  options: ChartDropdownOption<T>[];
};

type Props<T extends string> = {
  label: string;
  value: T;
  groups: ChartDropdownGroup<T>[];
  onChange: (value: T) => void;
  icon?: ReactNode;
  menuClassName?: string;
};

export function ChartToolbarDropdown<T extends string>({
  label,
  value,
  groups,
  onChange,
  icon,
  menuClassName,
}: Props<T>) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  const selectedLabel =
    groups.flatMap((g) => g.options).find((o) => o.value === value)?.label ?? label;

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className={`chart-toolbar-dropdown ${open ? "chart-toolbar-dropdown--open" : ""}`} ref={rootRef}>
      <button
        type="button"
        className="chart-toolbar-btn"
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
      >
        {icon ? <span className="chart-toolbar-btn-icon">{icon}</span> : null}
        <span className="chart-toolbar-btn-label">{selectedLabel}</span>
        <ChevronDown size={14} className="chart-toolbar-btn-chevron" />
      </button>
      {open ? (
        <div id={menuId} className={`chart-toolbar-menu ${menuClassName ?? ""}`} role="listbox">
          {groups.map((group) => (
            <div key={group.title} className="chart-toolbar-menu-group">
              <div className="chart-toolbar-menu-heading">{group.title}</div>
              {group.options.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  role="option"
                  aria-selected={opt.value === value}
                  className={`chart-toolbar-menu-item ${opt.value === value ? "chart-toolbar-menu-item--active" : ""} ${opt.disabled ? "chart-toolbar-menu-item--disabled" : ""}`}
                  disabled={opt.disabled}
                  title={opt.hint}
                  onClick={() => {
                    if (opt.disabled) return;
                    onChange(opt.value);
                    setOpen(false);
                  }}
                >
                  {opt.icon ? <span className="chart-toolbar-menu-icon">{opt.icon}</span> : null}
                  <span>{opt.label}</span>
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
