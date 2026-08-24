import { useMemo, useState } from "react";

import type { SystemEvent } from "../types";
import { visibleEntryStackSteps } from "../utils/entryStackSteps";

type Props = {
  events: SystemEvent[];
};

type EvalPayload = {
  symbol?: string;
  all_passed?: boolean;
  proposed_side?: string | null;
  selected_option?: string | null;
  time_band?: string;
  cycle_time?: string;
  atr_5m?: number;
  atr_entry?: number;
  entry_timeframe?: string;
  time_risk_multiplier?: number;
  daily_risk_multiplier?: number;
  effective_risk_fraction?: number | null;
  trade_strike_mode?: string;
  milestone2_strike_mode?: string;
  ledger_trades_today?: number;
  ledger_open_trades?: number;
  ledger_loss_trades_today?: number;
  ledger_exposure_pct?: number;
  ledger_day_pnl_pct?: number;
  steps?: Array<{ key?: string; passed?: boolean; detail?: string }>;
};

function formatPct(x: number | undefined): string {
  if (x === undefined || Number.isNaN(x)) return "—";
  return `${(x * 100).toFixed(2)}%`;
}

function toTitleCase(value: string): string {
  return value
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function parseEvalPayload(payload: Record<string, unknown>): EvalPayload {
  const rawSteps = Array.isArray(payload.steps) ? payload.steps : [];
  return {
    symbol: typeof payload.symbol === "string" ? payload.symbol : undefined,
    all_passed: typeof payload.all_passed === "boolean" ? payload.all_passed : undefined,
    proposed_side: typeof payload.proposed_side === "string" ? payload.proposed_side : null,
    selected_option: typeof payload.selected_option === "string" ? payload.selected_option : null,
    time_band: typeof payload.time_band === "string" ? payload.time_band : undefined,
    cycle_time: typeof payload.cycle_time === "string" ? payload.cycle_time : undefined,
    atr_5m: typeof payload.atr_5m === "number" ? payload.atr_5m : undefined,
    atr_entry: typeof payload.atr_entry === "number" ? payload.atr_entry : undefined,
    entry_timeframe: typeof payload.entry_timeframe === "string" ? payload.entry_timeframe : undefined,
    time_risk_multiplier:
      typeof payload.time_risk_multiplier === "number" ? payload.time_risk_multiplier : undefined,
    daily_risk_multiplier:
      typeof payload.daily_risk_multiplier === "number" ? payload.daily_risk_multiplier : undefined,
    effective_risk_fraction:
      typeof payload.effective_risk_fraction === "number" ? payload.effective_risk_fraction : null,
    trade_strike_mode:
      typeof payload.trade_strike_mode === "string"
        ? payload.trade_strike_mode
        : typeof payload.milestone2_strike_mode === "string"
          ? payload.milestone2_strike_mode
          : undefined,
    ledger_trades_today:
      typeof payload.ledger_trades_today === "number" ? payload.ledger_trades_today : undefined,
    ledger_open_trades: typeof payload.ledger_open_trades === "number" ? payload.ledger_open_trades : undefined,
    ledger_loss_trades_today:
      typeof payload.ledger_loss_trades_today === "number" ? payload.ledger_loss_trades_today : undefined,
    ledger_exposure_pct:
      typeof payload.ledger_exposure_pct === "number" ? payload.ledger_exposure_pct : undefined,
    ledger_day_pnl_pct:
      typeof payload.ledger_day_pnl_pct === "number" ? payload.ledger_day_pnl_pct : undefined,
    steps: rawSteps
      .filter((step): step is Record<string, unknown> => Boolean(step) && typeof step === "object")
      .map((step) => ({
        key: typeof step.key === "string" ? step.key : undefined,
        passed: typeof step.passed === "boolean" ? step.passed : undefined,
        detail: typeof step.detail === "string" ? step.detail : undefined,
      })),
  };
}

export function SignalLogsPage({ events }: Props) {
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const evalEvents = useMemo(
    () =>
      events
        .filter((e) => e.event_type.includes("EVAL"))
        .sort((a, b) => new Date(b.event_time).getTime() - new Date(a.event_time).getTime()),
    [events],
  );

  return (
    <section className="panel signal-logs-panel">
      <h3>Signal evaluation logs</h3>
      <p className="subtext" style={{ marginBottom: "10px" }}>
        Important checks for each cycle. Click <strong>View details</strong> to inspect all step outcomes and raw payload.
      </p>

      <div className="logs-wrap">
        {evalEvents.length === 0 ? (
          <p className="subtext">No signal evaluation events logged yet.</p>
        ) : (
          evalEvents.slice(0, 80).map((event) => {
            const payload = parseEvalPayload(event.payload);
            const visibleSteps = visibleEntryStackSteps(payload.steps ?? []);
            const failedSteps = visibleSteps.filter((step) => step.passed === false);
            const passedSteps = visibleSteps.filter((step) => step.passed === true);
            const expanded = expandedId === event.id;

            return (
              <article
                key={event.id}
                className={`eval-card ${payload.all_passed ? "eval-ready" : "eval-blocked"}`}
              >
                <div className="eval-card-head">
                  <div>
                    <span className="event-tag">Signal evaluation</span>
                    <p className="subtext eval-time">
                      Event: {new Date(event.event_time).toLocaleString()} | Cycle:{" "}
                      {payload.cycle_time ? new Date(payload.cycle_time).toLocaleString() : "—"}
                    </p>
                  </div>
                  <span className={`pill ${payload.all_passed ? "step-pass" : "step-fail"}`}>
                    {payload.all_passed ? "READY" : "BLOCKED"}
                  </span>
                </div>

                <div className="eval-metrics">
                  <span className="chip">Symbol: {payload.symbol ?? "—"}</span>
                  <span className="chip">Side: {payload.proposed_side ?? "Not selected"}</span>
                  <span className="chip">Option: {payload.selected_option ?? "Not selected"}</span>
                  <span className="chip">ATR 5m: {payload.atr_5m?.toFixed(4) ?? "—"}</span>
                  <span className="chip">
                    ATR entry ({payload.entry_timeframe ?? "—"}):{" "}
                    {payload.atr_entry?.toFixed(4) ?? payload.atr_5m?.toFixed(4) ?? "—"}
                  </span>
                  <span className="chip">
                    Eff. risk %:{" "}
                    {payload.effective_risk_fraction != null ? formatPct(payload.effective_risk_fraction) : "—"}
                  </span>
                  <span className="chip">Time band: {payload.time_band ?? "—"}</span>
                  <span className="chip">Strike mode: {payload.trade_strike_mode ?? payload.milestone2_strike_mode ?? "—"}</span>
                  <span className="chip">
                    Steps: {passedSteps.length} passed / {failedSteps.length} failed
                  </span>
                </div>

                {failedSteps.length > 0 ? (
                  <div className="eval-failures">
                    <p className="subtext" style={{ margin: 0 }}>
                      Failed checks
                    </p>
                    <div className="chips">
                      {failedSteps.map((step, idx) => (
                        <span key={`${step.key ?? "step"}-${idx}`} className="chip chip-fail" title={step.detail ?? ""}>
                          {toTitleCase(step.key ?? "Unknown step")}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button
                    type="button"
                    className={`btn ${expanded ? "solid" : "soft"}`}
                    onClick={() => setExpandedId(expanded ? null : event.id)}
                    aria-expanded={expanded}
                  >
                    {expanded ? "Hide details" : "View details"}
                  </button>
                </div>

                {expanded ? (
                  <>
                    <div className="chips">
                      <span className="chip">Trades today: {payload.ledger_trades_today ?? "—"}</span>
                      <span className="chip">Open trades: {payload.ledger_open_trades ?? "—"}</span>
                      <span className="chip">Loss trades: {payload.ledger_loss_trades_today ?? "—"}</span>
                      <span className="chip">
                        Exposure %: {payload.ledger_exposure_pct != null ? formatPct(payload.ledger_exposure_pct) : "—"}
                      </span>
                      <span className="chip">
                        Day PnL %: {payload.ledger_day_pnl_pct != null ? formatPct(payload.ledger_day_pnl_pct) : "—"}
                      </span>
                      <span className="chip">Time risk ×: {payload.time_risk_multiplier ?? "—"}</span>
                      <span className="chip">Daily risk ×: {payload.daily_risk_multiplier ?? "—"}</span>
                    </div>

                    {visibleSteps.length > 0 ? (
                      <div style={{ overflowX: "auto" }}>
                        <table className="steps-table">
                          <thead>
                            <tr>
                              <th>Step</th>
                              <th>Pass</th>
                              <th>Detail</th>
                            </tr>
                          </thead>
                          <tbody>
                            {visibleSteps.map((step, idx) => (
                              <tr key={`${step.key ?? "step"}-${idx}`}>
                                <td>
                                  <code>{step.key ?? "unknown"}</code>
                                </td>
                                <td>
                                  <span className={`pill ${step.passed ? "step-pass" : "step-fail"}`}>
                                    {step.passed ? "Yes" : "No"}
                                  </span>
                                </td>
                                <td style={{ whiteSpace: "normal" }}>{step.detail ?? "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : null}

                    <details className="eval-raw" open>
                      <summary>Raw payload</summary>
                      <pre className="json-inline">{JSON.stringify(event.payload, null, 2)}</pre>
                    </details>
                  </>
                ) : null}
              </article>
            );
          })
        )}
      </div>
    </section>
  );
}
