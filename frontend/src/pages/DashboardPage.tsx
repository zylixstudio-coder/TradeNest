import { Fragment, useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { NavLink } from "react-router-dom";

import { ConfirmBadge, DirectionBadge, IchimokuDetailRow } from "../components/RegimeBadges";
import { SignalLogicGuide } from "../components/SignalLogicGuide";
import { DASHBOARD_FIELD_HELP } from "../content/signalLogic";
import { APP_ROUTES } from "../routes";
import type {
  HealthResponse,
  PositionSnapshot,
  RegimeResponse,
  StatusResponse,
  SystemEvent,
} from "../types";
import { formatExitReason } from "../utils/tradingLog";

type Props = {
  health: HealthResponse | null;
  status: StatusResponse | null;
  regimes: RegimeResponse[];
  events: SystemEvent[];
  chartData: { symbol: string; score: number }[];
  openPositions: PositionSnapshot[];
  recentClosed: PositionSnapshot[];
};

type TradeDetailTarget =
  | { panel: "open"; id: number }
  | { panel: "closed"; id: number }
  | null;

type DashboardPageCard = {
  path: string;
  title: string;
  description: string;
  accent: "indigo" | "cyan" | "amber" | "rose" | "emerald" | "violet";
};

const TIER_BAR_COLORS: Record<number, string> = {
  3: "#22c55e",
  2: "#f59e0b",
  1: "#94a3b8",
};

const DASHBOARD_PAGE_CARDS: DashboardPageCard[] = [
  {
    path: "/settings",
    title: "Settings",
    description: "Adjust instrument controls, risk exits, and timeframe policy.",
    accent: "violet",
  },
  {
    path: "/trade-log",
    title: "Trade log",
    description: "Review live entries, exits, fills, and order history.",
    accent: "cyan",
  },
  {
    path: "/trading-chart",
    title: "Trading chart",
    description: "Inspect session candles with markers and trade context.",
    accent: "indigo",
  },
  {
    path: "/signal-checklist",
    title: "Signal checklist",
    description: "See the live gate-by-gate checklist before a trade is allowed.",
    accent: "emerald",
  },
  {
    path: "/events",
    title: "Events",
    description: "Browse sync warnings, regime events, and system activity.",
    accent: "amber",
  },
  {
    path: "/signal-logs",
    title: "Signal logs",
    description: "Inspect detailed signal evaluation steps and raw payloads.",
    accent: "rose",
  },
];

function pageCardRoute(path: string) {
  return APP_ROUTES.find((route) => route.path === path);
}

function th(title: string, key: keyof typeof DASHBOARD_FIELD_HELP) {
  const help = DASHBOARD_FIELD_HELP[key];
  return (
    <th title={help}>
      {title}
      {help ? <span className="th-hint"> ℹ</span> : null}
    </th>
  );
}

function formatDetailValue(value: string | number | boolean | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (typeof value === "number") {
    return Number.isFinite(value) ? value.toFixed(2) : "—";
  }
  return value;
}

export function DashboardPage(props: Props) {
  const { health, regimes, chartData, openPositions, recentClosed } = props;
  const [activeTradeDetail, setActiveTradeDetail] = useState<TradeDetailTarget>(null);
  const openPositionsPanelRef = useRef<HTMLElement | null>(null);
  const recentClosedPanelRef = useRef<HTMLElement | null>(null);

  const recentClosedTop5 = recentClosed.slice(0, 5);
  const activeSignals = regimes.filter((r) => r.confirmation_passed).length;
  const confirmationRate = regimes.length > 0 ? Math.round((activeSignals / regimes.length) * 100) : 0;
  const trackedSymbols = (health?.symbols?.length ? health.symbols : regimes.map((r) => r.symbol)).filter(
    (sym, idx, arr) => arr.indexOf(sym) === idx,
  );
  const trackedSymbolLabels = trackedSymbols.length ? trackedSymbols : ["No symbols"];

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      const openPanel = openPositionsPanelRef.current;
      const closedPanel = recentClosedPanelRef.current;
      if (
        activeTradeDetail &&
        target &&
        !openPanel?.contains(target) &&
        !closedPanel?.contains(target)
      ) {
        setActiveTradeDetail(null);
      }
    };

    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [activeTradeDetail]);

  const toggleTradeDetail = (panel: "open" | "closed", id: number) => {
    setActiveTradeDetail((current) => (current?.panel === panel && current.id === id ? null : { panel, id }));
  };

  return (
    <>
      <section className="dashboard-hero">
        <div className="dashboard-hero-copy">
          <p className="dashboard-eyebrow">Multi-instrument regime snapshot</p>
          <h2 className="dashboard-hero-title">Tracked symbols and live regime state</h2>
          <div className="dashboard-hero-trackers">
            <span className="dashboard-hero-trackers-label">Tracking</span>
            <div className="dashboard-hero-trackers-list">
              {trackedSymbolLabels.map((symbol) => (
                <span key={symbol} className="dashboard-symbol-pill">
                  {symbol}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="dashboard-page-launcher">
        <div className="panel-head dashboard-page-launcher__head">
          <div>
            <p className="dashboard-eyebrow">Quick pages</p>
            <h3>Jump straight to what you need</h3>
            <p className="subtext dashboard-page-launcher__lead">
              Open the most used pages directly from the dashboard.
            </p>
          </div>
        </div>
        <div className="dashboard-page-grid">
          {DASHBOARD_PAGE_CARDS.map((card) => {
            const route = pageCardRoute(card.path);
            const icon = route?.icon;
            const Icon = icon;
            return (
              <NavLink
                key={card.path}
                to={card.path}
                className={({ isActive }) =>
                  `dashboard-page-card dashboard-page-card--${card.accent} ${isActive ? "is-active" : ""}`
                }
                title={card.title}
                aria-label={`${card.title}: ${card.description}`}
              >
                <div className="dashboard-page-card__icon" aria-hidden="true">
                  {Icon ? <Icon size={20} strokeWidth={2.2} /> : null}
                </div>
                <div className="dashboard-page-card__body">
                  <strong>{card.title}</strong>
                  <p>{card.description}</p>
                </div>
                <span className="dashboard-page-card__cta">Open</span>
              </NavLink>
            );
          })}
        </div>
      </section>

      <SignalLogicGuide />

      <section className="panel-grid panel-grid--overview">
        <article className="panel panel--regime">
          <div className="panel-head">
            <h3>Live regime signals</h3>
            <span className="panel-badge">{confirmationRate}% confirmed</span>
          </div>
          <table className="regime-table">
            <thead>
              <tr>
                {th("Symbol", "symbol")}
                {th("Tier", "tier")}
                {th("Direction", "direction")}
                {th("ATR (5m)", "atr")}
                {th("Base ATR", "atr10")}
                {th("Confirm", "confirm")}
                {th("Updated", "updated")}
              </tr>
            </thead>
            <tbody>
              {regimes.length === 0 ? (
                <tr>
                  <td colSpan={7} className="empty-cell">
                    No regime data yet. Click <strong>Run cycle</strong> to classify.
                  </td>
                </tr>
              ) : (
                regimes.map((regime) => (
                  <Fragment key={regime.symbol}>
                    <tr className="regime-main-row">
                      <td>
                        <strong>{regime.symbol}</strong>
                      </td>
                      <td>
                        <span className={`pill ${regime.tier.toLowerCase()}`}>{regime.tier.replace("_", " ")}</span>
                      </td>
                      <td>
                        <DirectionBadge direction={regime.macro_direction} />
                      </td>
                      <td>
                        <span
                          className="atr-value"
                          title={
                            regime.details.atr_5m == null && regime.details.reason === "insufficient_candles"
                              ? `Need ${regime.details.need_5m ?? 15}× 5m bars and 3× 1h bars (have ${regime.details.have_5m ?? "?"} / ${regime.details.have_1h ?? "?"}).`
                              : undefined
                          }
                        >
                          {regime.details.atr_5m != null ? regime.details.atr_5m.toFixed(2) : "—"}
                        </span>
                        {regime.details.atr_5m == null && regime.details.reason === "insufficient_candles" ? (
                          <span className="atr-hint subtext"> ({regime.details.have_1h ?? 0}/3 1h)</span>
                        ) : null}
                      </td>
                      <td>
                        <span className="atr-value" title={regime.details.tier_atr_source ?? undefined}>
                          {regime.details.tier_atr != null ? regime.details.tier_atr.toFixed(2) : "—"}
                        </span>
                        {regime.details.tier_atr_source ? (
                          <span className="atr-hint subtext">
                            {" "}
                            ({regime.details.tier_atr_source.replaceAll("_", " ")})
                          </span>
                        ) : null}
                      </td>
                      <td>
                        <ConfirmBadge passed={regime.confirmation_passed} />
                      </td>
                      <td className="time-cell">{new Date(regime.snapshot_time).toLocaleString()}</td>
                    </tr>
                    <IchimokuDetailRow regime={regime} />
                  </Fragment>
                ))
              )}
            </tbody>
          </table>
        </article>

        <article className="panel panel--chart">
          <div className="panel-head">
            <h3>Tier distribution</h3>
            <span className="panel-badge">{confirmationRate}% confirmed</span>
          </div>
          <p className="subtext chart-legend">
            <span className="legend-dot" style={{ background: TIER_BAR_COLORS[3] }} /> Tier 1
            <span className="legend-dot" style={{ background: TIER_BAR_COLORS[2] }} /> Tier 2
            <span className="legend-dot" style={{ background: TIER_BAR_COLORS[1] }} /> Tier 3
          </p>
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }} barCategoryGap="32%" barGap={14}>
                <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="symbol" stroke="#64748b" tick={{ fontSize: 12 }} />
                <YAxis domain={[0.5, 3.5]} ticks={[1, 2, 3]} stroke="#64748b" tick={{ fontSize: 12 }} />
                <Tooltip
                  cursor={{ fill: "rgba(99, 102, 241, 0.08)" }}
                  formatter={(value) => {
                    const n = Number(value);
                    const label = n === 3 ? "Tier 1" : n === 2 ? "Tier 2" : "Tier 3";
                    return [label, "Regime tier"];
                  }}
                />
                <Bar dataKey="score" radius={[4, 4, 0, 0]} barSize={28}>
                  {chartData.map((entry) => (
                    <Cell key={entry.symbol} fill={TIER_BAR_COLORS[entry.score] ?? "#6366f1"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </article>
      </section>

      <section className="panel-grid panel-grid--equal">
        <article className="panel" ref={openPositionsPanelRef}>
          <h3>Open positions</h3>
          {openPositions.length === 0 ? (
            <p className="subtext">No open bot positions in DB.</p>
          ) : (
            <table className="trade-table trade-table--open">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Tier</th>
                  <th>Lots</th>
                  <th>Stop</th>
                  <th>Target</th>
                  <th>More</th>
                </tr>
              </thead>
              <tbody>
                {openPositions.map((p) => {
                  const expanded = activeTradeDetail?.panel === "open" && activeTradeDetail.id === p.id;
                  return (
                    <Fragment key={p.id}>
                      <tr className="trade-table-row">
                        <td>
                          <strong>{p.symbol}</strong>
                        </td>
                        <td>
                          <span className={`pill side-${p.side.toLowerCase()}`}>{p.side}</span>
                        </td>
                        <td>
                          <span className={`pill ${(p.tier_at_entry ?? "").toLowerCase()}`}>{p.tier_at_entry}</span>
                        </td>
                        <td>{p.quantity_lots}</td>
                        <td>{p.current_stop_price?.toFixed(2) ?? "—"}</td>
                        <td>{p.target_price?.toFixed(2) ?? "—"}</td>
                        <td>
                          <button
                            type="button"
                            className="trade-detail-trigger"
                            onClick={() => toggleTradeDetail("open", p.id)}
                          >
                            {expanded ? "Hide full" : "View full"}
                          </button>
                        </td>
                      </tr>
                      {expanded ? (
                        <tr className="trade-expand-row">
                          <td colSpan={7}>
                            <div className="trade-expand-card">
                              <div className="trade-expand-grid">
                                <div className="trade-expand-item">
                                  <span>Option</span>
                                  <strong>{p.option_tradingsymbol ?? "—"}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Entry time</span>
                                  <strong>{new Date(p.entry_time_utc).toLocaleString()}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Entry underlying</span>
                                  <strong>{formatDetailValue(p.entry_underlying_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Initial stop</span>
                                  <strong>{formatDetailValue(p.initial_stop_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Current stop</span>
                                  <strong>{formatDetailValue(p.current_stop_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Target</span>
                                  <strong>{formatDetailValue(p.target_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Risk / unit</span>
                                  <strong>{formatDetailValue(p.risk_per_unit)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Avg entry</span>
                                  <strong>{formatDetailValue(p.avg_entry_price_inr)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Avg exit</span>
                                  <strong>{formatDetailValue(p.avg_exit_price_inr)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Trailing armed</span>
                                  <strong>{formatDetailValue(p.trailing_armed)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Entry bias</span>
                                  <strong>{p.entry_tk_bias ?? "—"}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Status</span>
                                  <strong>{p.status}</strong>
                                </div>
                              </div>
                            </div>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          )}
        </article>
        <article className="panel" ref={recentClosedPanelRef}>
          <h3>Recent closed</h3>
          <p className="subtext">
            Exit reasons include stop, target, structure breaks, Tenkan failure, time stops, and end of session.
          </p>
          {recentClosedTop5.length === 0 ? (
            <p className="subtext">No closed trades yet.</p>
          ) : (
            <table className="trade-table trade-table--closed">
              <thead>
                <tr>
                  <th>Closed</th>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Reason</th>
                  <th>PnL ₹</th>
                  <th>More</th>
                </tr>
              </thead>
              <tbody>
                {recentClosedTop5.map((p) => {
                  const pnl = p.realized_pnl_inr;
                  const pnlClass = pnl == null ? "" : pnl >= 0 ? "pnl-positive" : "pnl-negative";
                  const expanded = activeTradeDetail?.panel === "closed" && activeTradeDetail.id === p.id;
                  return (
                    <Fragment key={p.id}>
                      <tr className="trade-table-row">
                        <td className="trade-table-time">
                          {p.closed_at_utc ? new Date(p.closed_at_utc).toLocaleString() : "—"}
                        </td>
                        <td>
                          <strong>{p.symbol}</strong>
                        </td>
                        <td>
                          <span className={`pill side-${p.side.toLowerCase()}`}>{p.side}</span>
                        </td>
                        <td title={p.exit_reason ?? undefined}>{formatExitReason(p.exit_reason)}</td>
                        <td className={pnlClass}>{pnl != null ? pnl.toFixed(2) : "—"}</td>
                        <td>
                          <button
                            type="button"
                            className="trade-detail-trigger"
                            onClick={() => toggleTradeDetail("closed", p.id)}
                          >
                            {expanded ? "Hide full" : "View full"}
                          </button>
                        </td>
                      </tr>
                      {expanded ? (
                        <tr className="trade-expand-row">
                          <td colSpan={6}>
                            <div className="trade-expand-card">
                              <div className="trade-expand-grid">
                                <div className="trade-expand-item">
                                  <span>Entry time</span>
                                  <strong>{new Date(p.entry_time_utc).toLocaleString()}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Closed time</span>
                                  <strong>{p.closed_at_utc ? new Date(p.closed_at_utc).toLocaleString() : "—"}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Tier</span>
                                  <strong>{p.tier_at_entry}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Lots</span>
                                  <strong>{p.quantity_lots}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Option</span>
                                  <strong>{p.option_tradingsymbol ?? "—"}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Entry underlying</span>
                                  <strong>{formatDetailValue(p.entry_underlying_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Initial stop</span>
                                  <strong>{formatDetailValue(p.initial_stop_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Current stop</span>
                                  <strong>{formatDetailValue(p.current_stop_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Target</span>
                                  <strong>{formatDetailValue(p.target_price)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Avg entry</span>
                                  <strong>{formatDetailValue(p.avg_entry_price_inr)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Avg exit</span>
                                  <strong>{formatDetailValue(p.avg_exit_price_inr)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>R multiple</span>
                                  <strong>{formatDetailValue(p.r_multiple)}</strong>
                                </div>
                                <div className="trade-expand-item trade-expand-item--wide">
                                  <span>Exit reason</span>
                                  <strong>{formatExitReason(p.exit_reason)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Trailing armed</span>
                                  <strong>{formatDetailValue(p.trailing_armed)}</strong>
                                </div>
                                <div className="trade-expand-item">
                                  <span>Status</span>
                                  <strong>{p.status}</strong>
                                </div>
                              </div>
                            </div>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          )}
        </article>
      </section>
    </>
  );
}
