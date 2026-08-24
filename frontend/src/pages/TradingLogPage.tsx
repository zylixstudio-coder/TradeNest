import { useEffect, useMemo, useRef, useState } from "react";

import { api } from "../api/client";
import { normalizeSymbolList } from "../utils/apiGuards";
import type { TradingActivityRow } from "../types";
import {
  isMinimalTradeAuditPayload,
  tradeRowActionKind,
  tradeRowSide,
  tradingRowCells,
  tradingRowPresentation,
} from "../utils/tradingLog";
import {
  clearTradeLogFilters,
  readTradeLogFilters,
  readTradeLogScrollTop,
  writeTradeLogFilters,
  writeTradeLogScrollTop,
} from "../utils/uiPreferences";

type Props = {
  tradingActivity: TradingActivityRow[];
  availableSymbols?: string[];
};

const ALL_SYMBOLS = "ALL";
const ALL_SIDES = "ALL";
const ALL_ACTIONS = "ALL";

type SideFilter = typeof ALL_SIDES | "LONG" | "SHORT";
type ActionFilter = typeof ALL_ACTIONS | "entry" | "skip" | "failed";

function sortChronologically(rows: TradingActivityRow[]): TradingActivityRow[] {
  return [...rows].sort(
    (a, b) => new Date(b.event_time).getTime() - new Date(a.event_time).getTime() || b.id - a.id,
  );
}

function mergeChronological(
  current: TradingActivityRow[],
  incoming: TradingActivityRow[],
): TradingActivityRow[] {
  const merged = new Map<number, TradingActivityRow>();
  for (const row of current) merged.set(row.id, row);
  for (const row of incoming) merged.set(row.id, row);
  return sortChronologically([...merged.values()]);
}

function getRowSymbol(row: TradingActivityRow): string {
  const payload = (row.payload ?? {}) as Record<string, unknown>;
  if (isMinimalTradeAuditPayload(payload)) return "NIFTY";
  return String(payload.symbol ?? "").trim().toUpperCase();
}

function getRowDateKey(row: TradingActivityRow): string {
  const date = new Date(row.event_time);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function matchesSideFilter(row: TradingActivityRow, sideFilter: SideFilter): boolean {
  if (sideFilter === ALL_SIDES) return true;
  return tradeRowSide(row) === sideFilter;
}

function matchesActionFilter(row: TradingActivityRow, actionFilter: ActionFilter): boolean {
  if (actionFilter === ALL_ACTIONS) return true;
  return tradeRowActionKind(row) === actionFilter;
}

function loadInitialFilters(): {
  symbolFilter: string;
  sideFilter: SideFilter;
  actionFilter: ActionFilter;
  dateFilter: string;
} {
  const saved = readTradeLogFilters();
  if (!saved) {
    return {
      symbolFilter: ALL_SYMBOLS,
      sideFilter: ALL_SIDES,
      actionFilter: ALL_ACTIONS,
      dateFilter: "",
    };
  }
  const side =
    saved.side === "LONG" || saved.side === "SHORT" || saved.side === ALL_SIDES
      ? (saved.side as SideFilter)
      : ALL_SIDES;
  const action =
    saved.action === "entry" || saved.action === "skip" || saved.action === "failed" || saved.action === ALL_ACTIONS
      ? (saved.action as ActionFilter)
      : ALL_ACTIONS;
  return {
    symbolFilter: saved.symbol.trim() || ALL_SYMBOLS,
    sideFilter: side,
    actionFilter: action,
    dateFilter: saved.date,
  };
}

export function TradingLogPage({ tradingActivity, availableSymbols }: Props) {
  const initialFilters = useMemo(() => loadInitialFilters(), []);
  const [symbolFilter, setSymbolFilter] = useState(initialFilters.symbolFilter);
  const [sideFilter, setSideFilter] = useState<SideFilter>(initialFilters.sideFilter);
  const [actionFilter, setActionFilter] = useState<ActionFilter>(initialFilters.actionFilter);
  const [dateFilter, setDateFilter] = useState(initialFilters.dateFilter);
  const logWrapRef = useRef<HTMLDivElement | null>(null);
  const scrollRestoreRef = useRef(readTradeLogScrollTop());
  const [fullTradingActivity, setFullTradingActivity] = useState<TradingActivityRow[]>(() =>
    sortChronologically(tradingActivity),
  );
  const [loadingFullHistory, setLoadingFullHistory] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const symbolOptions = useMemo(() => {
    const merged = new Set<string>();
    merged.add(ALL_SYMBOLS);
    for (const symbol of normalizeSymbolList(availableSymbols)) {
      merged.add(symbol.trim().toUpperCase());
    }
    for (const row of fullTradingActivity) {
      const symbol = getRowSymbol(row);
      if (symbol) merged.add(symbol);
    }
    return Array.from(merged).sort((a, b) => {
      if (a === ALL_SYMBOLS) return -1;
      if (b === ALL_SYMBOLS) return 1;
      return a.localeCompare(b);
    });
  }, [availableSymbols, fullTradingActivity]);

  useEffect(() => {
    setFullTradingActivity((current) => mergeChronological(current, tradingActivity));
  }, [tradingActivity]);

  useEffect(() => {
    if (!symbolOptions.includes(symbolFilter)) {
      setSymbolFilter(ALL_SYMBOLS);
    }
  }, [symbolFilter, symbolOptions]);

  useEffect(() => {
    writeTradeLogFilters({
      symbol: symbolFilter,
      date: dateFilter,
      side: sideFilter,
      action: actionFilter,
    });
  }, [actionFilter, dateFilter, sideFilter, symbolFilter]);

  useEffect(() => {
    const el = logWrapRef.current;
    if (!el) return;
    const savedTop = scrollRestoreRef.current;
    if (savedTop > 0) {
      el.scrollTop = savedTop;
    }
    let timer: number | null = null;
    const onScroll = () => {
      if (timer != null) window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        writeTradeLogScrollTop(el.scrollTop);
      }, 150);
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      el.removeEventListener("scroll", onScroll);
      if (timer != null) window.clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoadingFullHistory(true);
    setHistoryError(null);

    const params = new URLSearchParams({ all: "true", order: "desc" });

    api
      .get<TradingActivityRow[]>(`/trading/activity?${params.toString()}`)
      .then((res) => {
        if (!active) return;
        const rows = Array.isArray(res.data) ? res.data : [];
        setFullTradingActivity(sortChronologically(rows));
      })
      .catch(() => {
        if (active) {
          setHistoryError("Unable to load the full database history. Showing the cached recent rows instead.");
        }
      })
      .finally(() => {
        if (active) setLoadingFullHistory(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const filtered = useMemo(() => {
    return fullTradingActivity.filter((row) => {
      const matchesSymbol = symbolFilter === ALL_SYMBOLS || getRowSymbol(row) === symbolFilter;
      const matchesDate = !dateFilter || getRowDateKey(row) === dateFilter;
      const matchesSide = matchesSideFilter(row, sideFilter);
      const matchesAction = matchesActionFilter(row, actionFilter);
      return matchesSymbol && matchesDate && matchesSide && matchesAction;
    });
  }, [actionFilter, dateFilter, fullTradingActivity, sideFilter, symbolFilter]);

  return (
    <section className="panel trade-log-panel">
      <h3>Trade &amp; exit log</h3>
      <p className="subtext trade-log-hint">
        Scroll sideways on smaller screens - option, order id, and notes are full width.
        {loadingFullHistory ? " Loading full history..." : null}
        {historyError ? ` ${historyError}` : null}
      </p>

      <div className="trade-log-filter-bar">
        <label>
          Instrument
          <select value={symbolFilter} onChange={(e) => setSymbolFilter(e.target.value)}>
            {symbolOptions.map((symbol) => (
              <option key={symbol} value={symbol}>
                {symbol === ALL_SYMBOLS ? "All instruments" : symbol}
              </option>
            ))}
          </select>
        </label>

        <label>
          Date
          <input type="date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} />
        </label>

        <label>
          Side
          <select value={sideFilter} onChange={(e) => setSideFilter(e.target.value as SideFilter)}>
            <option value={ALL_SIDES}>All sides</option>
            <option value="LONG">LONG</option>
            <option value="SHORT">SHORT</option>
          </select>
        </label>

        <label>
          Entry type
          <select value={actionFilter} onChange={(e) => setActionFilter(e.target.value as ActionFilter)}>
            <option value={ALL_ACTIONS}>All entries</option>
            <option value="entry">Entries</option>
            <option value="skip">Skipped</option>
            <option value="failed">Failed</option>
          </select>
        </label>
      </div>

      <div className="trade-log-filter-summary">
        <span className="chip">Showing {filtered.length} rows</span>
        <button
          type="button"
          className="btn soft trade-log-clear"
          onClick={() => {
            setSymbolFilter(ALL_SYMBOLS);
            setDateFilter("");
            setSideFilter(ALL_SIDES);
            setActionFilter(ALL_ACTIONS);
            clearTradeLogFilters();
            scrollRestoreRef.current = 0;
            if (logWrapRef.current) logWrapRef.current.scrollTop = 0;
          }}
        >
          Clear filters
        </button>
      </div>

      <div className="trade-log-wrap" ref={logWrapRef}>
        <table className="steps-table trade-log-table">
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
              <th>Signal Level Rs</th>
              <th>Execution Avg Rs</th>
              <th className="col-wrap">Order ID</th>
              <th>Dry</th>
              <th>PnL Rs</th>
              <th>Net Day PnL Rs</th>
              <th>R</th>
              <th>Risk Rs</th>
              <th>Equity MTM Rs</th>
              <th className="col-notes">Exit / notes</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={18} className="col-empty">
                  No trading events yet. Run cycles - opens/closes appear here after the bot acts or skips.
                </td>
              </tr>
            ) : (
              filtered.map((row) => {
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
    </section>
  );
}
