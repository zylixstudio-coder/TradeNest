import { useEffect, useState } from "react";

import type { InstrumentTimeframeSetting, RegimeResponse } from "../types";

type Props = {
  setting: InstrumentTimeframeSetting;
  regime?: RegimeResponse | null;
  openCount: number;
  closedCount: number;
  saving?: boolean;
  onSave: (symbol: string, setting: InstrumentTimeframeSetting) => Promise<boolean>;
};

const MACRO_OPTIONS: Array<{ label: string; value: "4h" | "2h" | "1h" | "1d" }> = [
  { label: "4H macro", value: "4h" },
  { label: "2H macro", value: "2h" },
  { label: "1H macro", value: "1h" },
  { label: "1D macro", value: "1d" },
];

const CONFIRM_KEYS: Array<{
  label: string;
  key: keyof Pick<
    InstrumentTimeframeSetting,
    "use_4h" | "use_2h" | "use_1h" | "use_15m" | "use_10m" | "use_1m"
  >;
}> = [
  { label: "4H", key: "use_4h" },
  { label: "2H", key: "use_2h" },
  { label: "1H", key: "use_1h" },
  { label: "15M", key: "use_15m" },
  { label: "10M", key: "use_10m" },
  { label: "1M", key: "use_1m" },
];

const RISK_PERCENT_OPTIONS = Array.from({ length: 20 }, (_, idx) => (idx + 1) * 5) as number[];

function currentMacro(setting: InstrumentTimeframeSetting): "4h" | "2h" | "1h" | "1d" {
  if (setting.use_2h_macro) return "2h";
  if (setting.use_1h_macro) return "1h";
  if (setting.use_1d_macro) return "1d";
  return "4h";
}

function withMacro(setting: InstrumentTimeframeSetting, macro: "4h" | "2h" | "1h" | "1d"): InstrumentTimeframeSetting {
  return {
    ...setting,
    use_4h_macro: macro === "4h",
    use_2h_macro: macro === "2h",
    use_1h_macro: macro === "1h",
    use_1d_macro: macro === "1d",
  };
}

function settingsEqual(a: InstrumentTimeframeSetting, b: InstrumentTimeframeSetting): boolean {
  return (
    a.use_4h_macro === b.use_4h_macro &&
    a.use_2h_macro === b.use_2h_macro &&
    a.use_1h_macro === b.use_1h_macro &&
    a.use_1d_macro === b.use_1d_macro &&
    a.use_4h === b.use_4h &&
    a.use_2h === b.use_2h &&
    a.use_1h === b.use_1h &&
    a.use_15m === b.use_15m &&
    a.use_10m === b.use_10m &&
    a.use_1m === b.use_1m &&
    a.trade_enabled === b.trade_enabled &&
    a.use_fixed_stop_loss === b.use_fixed_stop_loss &&
    a.fixed_stop_loss_pct === b.fixed_stop_loss_pct &&
    a.use_fixed_target_price === b.use_fixed_target_price &&
    a.fixed_target_price_pct === b.fixed_target_price_pct &&
    a.theta_flat_exit_minutes === b.theta_flat_exit_minutes &&
    a.theta_flat_exit_max_r === b.theta_flat_exit_max_r &&
    a.universal_under_half_r_wait_minutes === b.universal_under_half_r_wait_minutes &&
    a.universal_under_half_r_min_r === b.universal_under_half_r_min_r &&
    a.base_atr_timeframe === b.base_atr_timeframe
  );
}

function normalizeRiskPct(value: number | null | undefined) {
  if (value == null || Number.isNaN(value) || value <= 0) {
    return RISK_PERCENT_OPTIONS[0];
  }
  return value;
}

function numericInputValue(value: number | null | undefined): string {
  return value == null ? "" : String(value);
}

function parseOptionalNumber(value: string): number | null {
  if (value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

type RiskPickerProps = {
  label: string;
  enabled: boolean;
  value: number;
  tone: "rose" | "emerald";
  disabled: boolean;
  onToggle: () => void;
  onPick: (value: number) => void;
};

function RiskPicker({ label, enabled, value, tone, disabled, onToggle, onPick }: RiskPickerProps) {
  const activeValue = normalizeRiskPct(value);

  return (
    <div className={`instrument-risk-picker instrument-risk-picker--${tone} ${enabled ? "is-on" : "is-off"}`}>
      <div className="instrument-risk-picker__head">
        <div>
          <strong>{label}</strong>
          <p>
            {enabled
              ? `Using fixed ${label.toLowerCase()}.`
              : "Default: strategy-managed. Click any preset to enable fixed values."}
          </p>
        </div>
        <button
          type="button"
          className={`instrument-risk-toggle ${enabled ? "is-on" : "is-off"}`}
          onClick={onToggle}
          disabled={disabled}
        >
          <span className="instrument-risk-toggle__dot" />
          {enabled ? "On" : "Off"}
        </button>
      </div>

      <div className="instrument-risk-picker__hint" aria-hidden="true">
        <span>Scroll right for more</span>
      </div>
      <div className={`instrument-risk-tabs ${enabled ? "is-on" : "is-off"}`} aria-label={`${label} presets`}>
        {RISK_PERCENT_OPTIONS.map((pct) => (
          <button
            key={pct}
            type="button"
            className={`instrument-risk-tab ${pct === activeValue ? "is-active" : ""}`}
            onClick={() => onPick(pct)}
            disabled={disabled}
          >
            {pct}%
          </button>
        ))}
      </div>
    </div>
  );
}

export function InstrumentTimeframeSettingsCard({
  setting,
  regime,
  openCount,
  closedCount,
  saving,
  onSave,
}: Props) {
  const [draft, setDraft] = useState(setting);
  const [isEditing, setIsEditing] = useState(false);

  useEffect(() => {
    if (!isEditing) {
      setDraft(setting);
    }
  }, [setting, isEditing]);

  if (!draft) {
    return null;
  }

  const macro = currentMacro(draft);
  const dirty = !settingsEqual(draft, setting);
  const readyToSave = isEditing && dirty && !saving;

  const updateBool = (
    key: keyof Pick<
      InstrumentTimeframeSetting,
      | "use_4h"
      | "use_2h"
      | "use_1h"
      | "use_15m"
      | "use_10m"
      | "use_1m"
      | "trade_enabled"
    >,
  ) => {
    setDraft((prev) => (prev ? { ...prev, [key]: !prev[key] } : prev));
  };

  const updateRiskToggle = (key: "use_fixed_stop_loss" | "use_fixed_target_price", pctKey: "fixed_stop_loss_pct" | "fixed_target_price_pct") => {
    setDraft((prev) => {
      if (!prev) return prev;
      const nextEnabled = !prev[key];
      return {
        ...prev,
        [key]: nextEnabled,
        [pctKey]: nextEnabled ? normalizeRiskPct(prev[pctKey]) : prev[pctKey],
      };
    });
  };

  const updateRiskPct = (
    enabledKey: "use_fixed_stop_loss" | "use_fixed_target_price",
    pctKey: "fixed_stop_loss_pct" | "fixed_target_price_pct",
    value: number,
  ) => {
    setDraft((prev) =>
      prev
        ? {
            ...prev,
            [enabledKey]: true,
            [pctKey]: value,
          }
        : prev,
    );
  };

  const updateExitNumber = (
    key: keyof Pick<
      InstrumentTimeframeSetting,
      | "theta_flat_exit_minutes"
      | "theta_flat_exit_max_r"
      | "universal_under_half_r_wait_minutes"
      | "universal_under_half_r_min_r"
    >,
    value: string,
  ) => {
    setDraft((prev) => (prev ? { ...prev, [key]: parseOptionalNumber(value) } : prev));
  };

  const beginEditing = () => {
    setDraft(setting);
    setIsEditing(true);
  };

  const cancelEditing = () => {
    setDraft(setting);
    setIsEditing(false);
  };

  const saveChanges = async () => {
    if (!readyToSave) return;
    const saved = await onSave(draft.symbol, draft);
    if (saved) {
      setIsEditing(false);
    }
  };

  return (
    <article
      className={`instrument-card instrument-card--settings ${isEditing ? "instrument-card--editing" : "instrument-card--locked"}`}
    >
      <div className="instrument-card__head">
        <div>
          <strong>{draft.symbol}</strong>
          <p className="subtext instrument-card__subtext">
            Applies only to {draft.symbol} and takes effect on the next cycle.
          </p>
        </div>
        <span className={`pill ${regime?.tier.toLowerCase() ?? "slate"}`}>
          {regime?.tier?.replace("_", " ") ?? "No regime"}
        </span>
      </div>

      <div className="instrument-card__metrics">
        <span>Open: {openCount}</span>
        <span>Closed: {closedCount}</span>
        <span>Updated: {draft.updated_at ? new Date(draft.updated_at).toLocaleString() : "N/A"}</span>
        <span
          className={`instrument-settings-state ${
            isEditing ? "instrument-settings-state--editing" : "instrument-settings-state--saved"
          }`}
        >
          {isEditing ? (dirty ? "Editing changes" : "Editing mode") : "Saved"}
        </span>
      </div>

      <div className="instrument-settings-grid">
        <label>
          Macro timeframe
          <select
            value={macro}
            disabled={!isEditing || Boolean(saving)}
            onChange={(event) =>
              setDraft((prev) => (prev ? withMacro(prev, event.target.value as typeof macro) : prev))
            }
          >
            {MACRO_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Base ATR
          <select
            value={draft.base_atr_timeframe}
            disabled={!isEditing || Boolean(saving)}
            onChange={(event) =>
              setDraft((prev) =>
                prev ? { ...prev, base_atr_timeframe: event.target.value as "5m" | "10m" } : prev,
              )
            }
          >
            <option value="5m">5 minutes</option>
            <option value="10m">10 minutes</option>
          </select>
        </label>
      </div>

      <div className="instrument-settings-trade">
        <label className={`instrument-trade-switch ${!isEditing || saving ? "is-disabled" : ""}`}>
          <span className="instrument-trade-switch__label">
            <strong>Trade enabled</strong>
            <span>{draft.trade_enabled ? "Enabled" : "Disabled"}</span>
          </span>
          <span className="instrument-trade-switch__control" aria-hidden="true">
            <input
              type="checkbox"
              checked={Boolean(draft.trade_enabled)}
              disabled={!isEditing || Boolean(saving)}
              onChange={() => updateBool("trade_enabled")}
            />
            <span className={`instrument-trade-switch__track ${draft.trade_enabled ? "is-on" : "is-off"}`}>
              <span className="instrument-trade-switch__thumb" />
            </span>
          </span>
        </label>
      </div>

      <div className="instrument-risk-grid">
        <RiskPicker
          label="Stop loss"
          enabled={draft.use_fixed_stop_loss}
          value={draft.fixed_stop_loss_pct}
          tone="rose"
          disabled={!isEditing || Boolean(saving)}
          onToggle={() => updateRiskToggle("use_fixed_stop_loss", "fixed_stop_loss_pct")}
          onPick={(value) => updateRiskPct("use_fixed_stop_loss", "fixed_stop_loss_pct", value)}
        />
        <RiskPicker
          label="Target price"
          enabled={draft.use_fixed_target_price}
          value={draft.fixed_target_price_pct}
          tone="emerald"
          disabled={!isEditing || Boolean(saving)}
          onToggle={() => updateRiskToggle("use_fixed_target_price", "fixed_target_price_pct")}
          onPick={(value) => updateRiskPct("use_fixed_target_price", "fixed_target_price_pct", value)}
        />
      </div>

      <div className="instrument-exit-grid">
        <div className="instrument-settings-section-title">Exit rules</div>
        <label>
          Theta flat minutes
          <input
            type="number"
            min="0"
            step="1"
            inputMode="numeric"
            placeholder="Global"
            value={numericInputValue(draft.theta_flat_exit_minutes)}
            disabled={!isEditing || Boolean(saving)}
            onChange={(event) => updateExitNumber("theta_flat_exit_minutes", event.target.value)}
          />
        </label>
        <label>
          Theta flat max R
          <input
            type="number"
            min="0"
            step="0.01"
            inputMode="decimal"
            placeholder="Global"
            value={numericInputValue(draft.theta_flat_exit_max_r)}
            disabled={!isEditing || Boolean(saving)}
            onChange={(event) => updateExitNumber("theta_flat_exit_max_r", event.target.value)}
          />
        </label>
        <label>
          Under 0.5R wait
          <input
            type="number"
            min="0"
            step="1"
            inputMode="numeric"
            placeholder="Global"
            value={numericInputValue(draft.universal_under_half_r_wait_minutes)}
            disabled={!isEditing || Boolean(saving)}
            onChange={(event) => updateExitNumber("universal_under_half_r_wait_minutes", event.target.value)}
          />
        </label>
        <label>
          Under 0.5R min R
          <input
            type="number"
            min="0"
            step="0.01"
            inputMode="decimal"
            placeholder="Global"
            value={numericInputValue(draft.universal_under_half_r_min_r)}
            disabled={!isEditing || Boolean(saving)}
            onChange={(event) => updateExitNumber("universal_under_half_r_min_r", event.target.value)}
          />
        </label>
      </div>

      <div className="instrument-settings-checks">
        <div className="instrument-settings-section-title">Confirmation Timeframes</div>
        {CONFIRM_KEYS.map((item) => (
          <label key={item.key} className={`toggle-row ${!isEditing || saving ? "is-disabled" : ""}`}>
            <input
              type="checkbox"
              checked={Boolean(draft[item.key])}
              disabled={!isEditing || Boolean(saving)}
              onChange={() => updateBool(item.key)}
            />
            {item.label}
          </label>
        ))}
      </div>

      <div className="instrument-settings-actions">
        {isEditing ? (
          <>
            <button
              type="button"
              className="btn instrument-settings-action instrument-settings-action--save"
              onClick={() => void saveChanges()}
              disabled={!readyToSave}
            >
              {saving ? "Saving..." : "Save"}
            </button>
            <button
              type="button"
              className="btn instrument-settings-action instrument-settings-action--cancel"
              onClick={cancelEditing}
              disabled={Boolean(saving)}
            >
              Cancel
            </button>
          </>
        ) : (
          <button
            type="button"
            className="btn instrument-settings-action instrument-settings-action--reset"
            onClick={beginEditing}
            disabled={Boolean(saving)}
          >
            Edit settings
          </button>
        )}
      </div>
    </article>
  );
}
