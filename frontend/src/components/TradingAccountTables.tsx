import { useMemo, useState } from "react";

import type { PositionSnapshot, TradingActivityRow } from "../types";
import { tradingRowCells, tradingRowPresentation } from "../utils/tradingLog";

type Props = {
  openPositions: PositionSnapshot[];
  tradingActivity: TradingActivityRow[];
};

type AccountTab = "positions" | "orders";
type OrderFilter = "all" | "filled" | "rejected" | "skipped";

function matchesOrderFilter(row: TradingActivityRow, filter: OrderFilter): boolean {
  const t = row.event_type;
  switch (filter) {
    case "all":
      return true;
    case "filled":
      return t.includes("OPENED") || t.includes("CLOSED");
    case "rejected":
      return t.includes("FAILED");
    case "skipped":
      return t.includes("SKIP");
    default:
      return true;
  }
}

export function TradingAccountTables({ openPositions, tradingActivity }: Props) {
  const [tab, setTab] = useState<AccountTab>("positions");
  const [orderFilter, setOrderFilter] = useState<OrderFilter>("all");

  const filteredOrders = useMemo(
    () => tradingActivity.filter((row) => matchesOrderFilter(row, orderFilter)),
    [orderFilter, tradingActivity],
  );

  return (
    <section className="panel panel--account-manager">
      <div className="account-manager-head">
        <h3>Account manager</h3>
        <p className="subtext">Bot positions and trade activity for the current session.</p>
      </div>

      <div className="account-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "positions"}
          className={`account-tab ${tab === "positions" ? "account-tab--active" : ""}`}
          onClick={() => setTab("positions")}
        >
          Positions
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "orders"}
          className={`account-tab ${tab === "orders" ? "account-tab--active" : ""}`}
          onClick={() => setTab("orders")}
        >
          Orders
        </button>
      </div>

      {tab === "orders" ? (
        <div className="account-order-filters">
          {(
            [
              ["all", "All"],
              ["filled", "Filled"],
              ["skipped", "Skipped"],
              ["rejected", "Rejected"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`account-filter-pill ${orderFilter === value ? "account-filter-pill--active" : ""}`}
              onClick={() => setOrderFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
      ) : null}

      <div className="account-table-wrap">
        {tab === "positions" ? (
          <table className="account-table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Exchange</th>
                <th>Buy/Sell</th>
                <th>Product</th>
                <th>Net Qty</th>
                <th>Index entry</th>
                <th>Index stop</th>
                <th>Target</th>
                <th>Option entry ₹</th>
                <th>Realized PnL</th>
                <th>Unrealized PnL</th>
              </tr>
            </thead>
            <tbody>
              {openPositions.length === 0 ? (
                <tr>
                  <td colSpan={11} className="account-empty-cell">
                    There are no open positions in your trading account yet.
                  </td>
                </tr>
              ) : (
                openPositions.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <strong>{p.option_tradingsymbol ?? p.symbol}</strong>
                    </td>
                    <td>NFO</td>
                    <td>
                      <span className={`pill side-${p.side.toLowerCase()}`}>{p.side}</span>
                    </td>
                    <td>MIS</td>
                    <td>{p.quantity_lots}</td>
                    <td>{p.entry_underlying_price?.toFixed(2) ?? "—"}</td>
                    <td>{p.current_stop_price?.toFixed(2) ?? "—"}</td>
                    <td>{p.target_price?.toFixed(2) ?? "—"}</td>
                    <td>{p.avg_entry_price_inr?.toFixed(2) ?? "—"}</td>
                    <td>—</td>
                    <td>—</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        ) : (
          <div className="trade-log-wrap account-orders-wrap">
            <table className="steps-table trade-log-table account-orders-table">
              <thead>
                <tr>
                  <th className="col-time">Time (local)</th>
                  <th className="col-action">Action</th>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Tier</th>
                  <th className="col-wrap">Option</th>
                  <th>Lots</th>
                  <th>Contracts</th>
                  <th>Signal Level ₹</th>
                  <th>Execution Avg ₹</th>
                  <th className="col-wrap">Order ID</th>
                  <th>Dry</th>
                  <th>PnL ₹</th>
                  <th>Net Day PnL ₹</th>
                  <th>R</th>
                  <th>Risk ₹</th>
                  <th>Equity MTM ₹</th>
                  <th className="col-notes">Exit / notes</th>
                </tr>
              </thead>
              <tbody>
                {filteredOrders.length === 0 ? (
                  <tr>
                    <td colSpan={18} className="col-empty">
                      There is no trading data here yet.
                    </td>
                  </tr>
                ) : (
                  filteredOrders.map((row) => {
                    const pres = tradingRowPresentation(row);
                    const c = tradingRowCells(row);
                    return (
                      <tr key={`${row.id}-${row.event_time}`}>
                        <td className="col-time">
                          <div>{c.time}</div>
                          {c.showEntryAt && c.entryAtLabel ? (
                            <div className="trade-log-subtime">Opened {c.entryAtLabel}</div>
                          ) : null}
                        </td>
                        <td className="col-action">
                          <span className={`pill ${pres.pillClass}`}>{pres.actionLabel}</span>
                        </td>
                        <td>{c.symbol}</td>
                        <td>{c.side}</td>
                        <td>{c.tier}</td>
                        <td className="col-wrap" title={String(c.option)}>
                          {c.option}
                        </td>
                        <td>{c.lots}</td>
                        <td>{c.contracts}</td>
                        <td>{c.signalLevelPx}</td>
                        <td>{c.avgPx}</td>
                        <td className="col-wrap" title={String(c.orderId)}>
                          <code className="trade-log-mono">{c.orderId}</code>
                        </td>
                        <td>{c.dryRun}</td>
                        <td>{c.pnl}</td>
                        <td>{c.netDayPnl}</td>
                        <td>{c.rMultiple}</td>
                        <td>{c.riskBudget}</td>
                        <td>{c.equityMtm}</td>
                        <td className="col-notes">
                          {c.notesIsJson ? (
                            <pre className="trade-log-error" title={c.notes}>
                              {c.notes}
                            </pre>
                          ) : (
                            <span className="trade-log-notes">{c.notes}</span>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
