import axios from "axios";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api } from "../api/client";
import type { HealthResponse, RegimeResponse, SignalPreviewResponse } from "../types";
import { normalizeSymbolList } from "../utils/apiGuards";
import { visibleEntryStackSteps } from "../utils/entryStackSteps";
import { formatStopDetail } from "../utils/tradingLog";

type Props = {
  health: HealthResponse | null;
  regimes: RegimeResponse[];
};

function formatPct(x: number | undefined): string {
  if (x === undefined || Number.isNaN(x)) return "—";
  return `${(x * 100).toFixed(2)}%`;
}
export function SignalPreviewPage({ health, regimes }: Props) {
  const symbols = useMemo(() => {
    const fromHealth = normalizeSymbolList(health?.symbols);
    if (fromHealth.length > 0) return fromHealth;
    const uniq = [...new Set(regimes.map((r) => r.symbol).filter(Boolean))];
    return uniq.length > 0 ? uniq : ["NIFTY"];
  }, [health?.symbols, regimes]);

  const [symbol, setSymbol] = useState(symbols[0] ?? "NIFTY");
  const [preview, setPreview] = useState<SignalPreviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);
  const loadingRef = useRef(false);

  const regimeSnapshotTime = useMemo(
    () => regimes.find((r) => r.symbol === symbol)?.snapshot_time,
    [regimes, symbol],
  );

  useEffect(() => {
    if (symbols.length && !symbols.includes(symbol)) {
      setSymbol(symbols[0]);
    }
  }, [symbols, symbol]);

  const loadPreview = useCallback(async (opts?: { background?: boolean }) => {
    if (!symbol.trim() || loadingRef.current) return;
    loadingRef.current = true;
    if (!opts?.background) {
      setLoading(true);
      setErr(null);
    }
    try {
      const res = await api.get<SignalPreviewResponse>(
        `/signals/trade-preview?symbol=${encodeURIComponent(symbol.trim())}`,
        { timeout: 45000 },
      );
      setPreview(res.data);
      setLastRefreshed(new Date());
    } catch (e: unknown) {
      if (!opts?.background) {
        let msg = "Failed to load signal preview.";
        if (axios.isAxiosError(e)) {
          const data = e.response?.data as { error?: string } | undefined;
          if (data?.error) msg = data.error;
          else if (e.code === "ECONNABORTED") msg = "Signal preview timed out (broker or network slow).";
        }
        setErr(msg);
        setPreview(null);
      }
    } finally {
      loadingRef.current = false;
      if (!opts?.background) setLoading(false);
    }
  }, [symbol]);

  useEffect(() => {
    void loadPreview();
  }, [loadPreview]);

  useEffect(() => {
    if (!regimeSnapshotTime) return;
    void loadPreview({ background: true });
  }, [regimeSnapshotTime, loadPreview]);

  useEffect(() => {
    const timer = setInterval(() => void loadPreview({ background: true }), 15_000);
    return () => clearInterval(timer);
  }, [loadPreview]);

  const targetRMultiple =
    typeof preview?.trade_plan?.target_r_multiple === "number" &&
    Number.isFinite(preview.trade_plan.target_r_multiple)
      ? preview.trade_plan.target_r_multiple
      : 2;
  const targetRule =
    typeof preview?.trade_plan?.target_detail === "string" ? preview.trade_plan.target_detail : "";
  const targetLabel = targetRule.startsWith("fixed_target_pct_")
    ? `Fixed target ${targetRule.slice("fixed_target_pct_".length)}%`
    : `${String(targetRMultiple).replace(/\.0+$/, "")}R target`;

  return (
    <>
      <section className="panel signal-preview-panel">
        <h3>Trade signal checklist</h3>
        <p className="subtext" style={{ marginBottom: "14px" }}>
          Shows whether today&apos;s entry rules would allow a trade: stored regime snapshot and 5‑minute candles,
          ledger limits, entry stack gates, optional structural trade plan, and Greeks/strike gate — same evaluation as
          the live loop. Refreshes automatically every ~15s and when regime data updates (no manual reload needed).
        </p>

        <div className="form-grid">
          <label>
            Symbol
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              {symbols.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label style={{ alignSelf: "end" }}>
            <span className="subtext">Refresh preview</span>
            <button type="button" className="btn solid" onClick={() => void loadPreview()} disabled={loading}>
              {loading ? "Loading…" : "Reload now"}
            </button>
          </label>
        </div>
        {lastRefreshed ? (
          <p className="subtext" style={{ marginTop: "6px" }}>
            Last updated {lastRefreshed.toLocaleTimeString()}
          </p>
        ) : null}

        {err ? <div className="error">{err}</div> : null}

        {preview ? (
          <>
            <div className="stats-grid compact" style={{ marginTop: "12px" }}>
              <div className="stat-card">
                <p>Stack</p>
                <h2 style={{ fontSize: "22px" }}>
                  <span className={`pill ${preview.all_passed ? "tier_1" : "tier_3"}`}>
                    {preview.all_passed ? "ALL PASSED" : "BLOCKED"}
                  </span>
                </h2>
              </div>
              <div className="stat-card">
                <p>Proposed side</p>
                <h2 style={{ fontSize: "22px" }}>{preview.proposed_side ?? "Not selected"}</h2>
              </div>
              <div className="stat-card">
                <p>Strike selection</p>
                <h2 style={{ fontSize: "18px" }}>{preview.trade_strike_mode ?? preview.milestone2_strike_mode ?? "—"}</h2>
              </div>
              <div className="stat-card">
                <p>Option symbol</p>
                <h2 style={{ fontSize: "14px", wordBreak: "break-all" }} title={preview.selected_option_tradingsymbol ?? ""}>
                  {preview.selected_option_tradingsymbol ?? "Not selected"}
                </h2>
              </div>
            </div>

            <div className="chips" style={{ marginTop: "12px" }}>
              <span className="chip">ATR 5m: {preview.atr_5m?.toFixed(4) ?? "—"}</span>
              <span className="chip">
                ATR entry ({preview.entry_timeframe ?? "—"}):{" "}
                {preview.atr_entry?.toFixed(4) ?? preview.atr_5m?.toFixed(4) ?? "—"}
              </span>
              <span className="chip">Time band: {preview.time_band}</span>
              <span className="chip">Time risk ×: {preview.time_risk_multiplier}</span>
              <span className="chip">Daily risk ×: {preview.daily_risk_multiplier}</span>
              <span className="chip">
                Eff. risk %:{" "}
                {preview.effective_risk_fraction != null ? formatPct(preview.effective_risk_fraction) : "—"}
              </span>
              <span className="chip">Stop ATR cap: {preview.max_stop_atr_cap?.toFixed(2) ?? "—"}</span>
              <span className="chip">Regime snap: {new Date(preview.regime_snapshot_time).toLocaleString()}</span>
            </div>

            <h4 style={{ marginTop: "20px", marginBottom: "8px", color: "#0f172a" }}>Ledger & limits (today)</h4>
            <div className="chips">
              <span className="chip">Trades opened: {preview.ledger_trades_today ?? "—"}</span>
              <span className="chip">Open trades: {preview.ledger_open_trades ?? "—"}</span>
              <span className="chip">Loss trades: {preview.ledger_loss_trades_today ?? "—"}</span>
              <span className="chip">Exposure %: {formatPct(preview.ledger_exposure_pct)}</span>
              <span className="chip">Day PnL %: {formatPct(preview.ledger_day_pnl_pct)}</span>
              <span className="chip">Red-day streak: {preview.consecutive_red_days ?? "—"}</span>
            </div>

            {preview.trade_plan ? (
              <>
                <h4 style={{ marginTop: "20px", marginBottom: "8px", color: "#0f172a" }}>
                  Trade plan ({targetLabel})
                </h4>
                <table className="steps-table" style={{ maxWidth: "520px", marginBottom: "12px" }}>
                  <tbody>
                    {(
                      [
                        ["Entry (index)", preview.trade_plan.entry_price],
                        ["Stop (index)", preview.trade_plan.stop_price],
                        ["Target (index)", preview.trade_plan.target_price],
                        ["Risk / unit", preview.trade_plan.risk_per_unit],
                        ["Stop rule", formatStopDetail(preview.trade_plan.stop_detail)],
                        [
                          "Target rule",
                          typeof preview.trade_plan.target_detail === "string"
                            ? preview.trade_plan.target_detail.replaceAll("_", " ")
                            : `${targetRMultiple}R`,
                        ],
                      ] as const
                    ).map(([label, val]) => (
                      <tr key={label}>
                        <td>
                          <strong>{label}</strong>
                        </td>
                        <td>
                          {typeof val === "number" && Number.isFinite(val) ? val.toFixed(2) : String(val ?? "—")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <details className="logic-section" style={{ marginTop: "8px" }}>
                  <summary className="logic-section-summary" style={{ fontSize: "0.9rem" }}>
                    Raw trade plan JSON
                  </summary>
                  <pre className="json-block">{JSON.stringify(preview.trade_plan, null, 2)}</pre>
                </details>
              </>
            ) : null}

            <h4 style={{ marginTop: "20px", marginBottom: "8px", color: "#0f172a" }}>Evaluation steps</h4>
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
                  {visibleEntryStackSteps(preview.steps ?? []).map((s) => (
                    <tr key={s.key}>
                      <td>
                        <code>{s.key}</code>
                      </td>
                      <td>
                        <span className={`pill ${s.passed ? "step-pass" : "step-fail"}`}>{s.passed ? "Yes" : "No"}</span>
                      </td>
                      <td style={{ whiteSpace: "normal" }}>{s.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="subtext" style={{ marginTop: "12px" }}>
              {preview.note}
            </p>
          </>
        ) : !loading && !err ? (
          <p className="subtext">Select a symbol and load preview.</p>
        ) : null}
      </section>

    </>
  );
}
