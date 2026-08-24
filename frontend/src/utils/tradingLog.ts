import type { TradingActivityRow } from "../types";

const MISSING = "NA";

function fmt(v: unknown): string {
  if (v === undefined || v === null || v === "") return MISSING;
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "number") return Number.isFinite(v) ? String(v) : MISSING;
  return String(v);
}

function fmtMoney(v: unknown): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return MISSING;
  return v.toFixed(2);
}

function fmtR(v: unknown): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return MISSING;
  return v.toFixed(3);
}

/** Human-readable exit reasons (backend exit_engine + orchestrator). */
const EXIT_REASON_LABELS: Record<string, string> = {
  stop_hit: "Stop loss hit",
  tier1_opposite_bos: "Tier 1 - opposite break of structure",
  tier1_kijun_break: "Tier 1 - Kijun break (confirmed closes)",
  momentum_failure_tenkan: "Momentum failure - Tenkan",
  tier3_time_stop: "Tier 3 - time stop 22 min",
  universal_under_half_R_after_2h: "Under 0.5R after 2 hrs",
  universal_under_half_R_after_30m: "Under 0.5R after 2 hrs",
  theta_flat_stagnation: "Theta flat - no progress ~20 min",
  end_of_session_15_10: "End of session (3:10 PM IST)",
  end_of_session_23_25: "End of session (11:25 PM IST)",
  entry_rejected: "Entry rejected by broker",
  market_closed: "Market closed (no order sent)",
  baseline_reset: "Baseline / session reset",
  invalid_ohlc_series: "Invalid candle data",
  invalid_risk_per_unit: "Invalid risk sizing",
};

export function formatExitReason(reason: unknown): string {
  const raw = fmt(reason);
  if (raw === MISSING) return raw;
  if (raw.startsWith("target_") && raw.endsWith("R")) {
    const rMultiple = raw.slice("target_".length, -1).replaceAll("_", ".");
    return `Target hit (${rMultiple}R)`;
  }
  if (EXIT_REASON_LABELS[raw]) return EXIT_REASON_LABELS[raw];
  return raw.replaceAll("_", " ");
}

function formatNoOptionSymbolDetail(payload: Record<string, unknown>): string {
  const parts = [formatExitReason(payload.reason)];
  const spot = payload.option_spot;
  const step = payload.strike_step;
  const ladder = payload.option_candidate_ladder;
  if (typeof spot === "number" && Number.isFinite(spot)) {
    parts.push(`spot=${spot.toFixed(2)}`);
  }
  if (typeof step === "number" && Number.isFinite(step)) {
    parts.push(`step=${step}`);
  }
  if (Array.isArray(ladder) && ladder.length > 0) {
    const strikes = ladder
      .map((x) => (typeof x === "number" && Number.isFinite(x) ? String(Math.trunc(x)) : ""))
      .filter((x) => x.length > 0);
    if (strikes.length > 0) {
      parts.push(`tried=[${strikes.join(", ")}]`);
    }
  }
  return parts.join(" | ");
}

/** Trade-plan stop_detail from build_trade_plan (signal preview / logs). */
export function formatStopDetail(detail: unknown): string {
  const raw = fmt(detail);
  if (raw === MISSING) return raw;
  if (raw.startsWith("atr_") && raw.endsWith("x")) {
    const mult = raw.slice(4, -1);
    return `${mult}x ATR(14) dynamic stop (updates each 5m)`;
  }
  if (raw.startsWith("fixed_pct_")) {
    return `Fixed ${raw.slice("fixed_pct_".length)}% index stop (legacy)`;
  }
  if (raw === "structural_capped_below_entry" || raw === "structural_capped_above_entry") {
    return "Structural swing stop (ATR-capped)";
  }
  if (raw === "swing_low_uncapped" || raw === "swing_high_uncapped") {
    return "Structural swing stop";
  }
  return raw.replaceAll("_", " ");
}

export function formatTkBias(bias: unknown): string {
  const raw = String(bias ?? "").toUpperCase();
  if (raw === "BULL") return "TK bullish";
  if (raw === "BEAR") return "TK bearish";
  return "-";
}

export function formatFailedError(payload: Record<string, unknown>): string {
  const err = payload.error;
  if (err && typeof err === "object" && err !== null) {
    const e = err as Record<string, unknown>;
    const postSubmitStatus = String(e.order_status ?? "");
    const postSubmitReason = String(e.order_status_reason ?? "");
    if (postSubmitStatus || postSubmitReason) {
      const parts = [
        String(e.error ?? "Order failed"),
        postSubmitStatus,
        postSubmitReason,
      ].filter((x) => x && x !== "undefined");
      if (parts.length) return parts.join(" | ");
    }
    const inner = e.payload;
    const code =
      inner && typeof inner === "object" && inner !== null
        ? String((inner as Record<string, unknown>).errorCode ?? "")
        : "";
    const msg =
      inner && typeof inner === "object" && inner !== null
        ? String((inner as Record<string, unknown>).errorMessage ?? "")
        : "";
    const parts = [String(e.error ?? "Order failed").replace(/^Dhan API \d+: /, ""), code, msg].filter(
      (x) => x && x !== "undefined",
    );
    if (parts.length) return parts.join(" | ");
  }
  if (typeof err === "string") return err;
  try {
    return JSON.stringify(err ?? payload, null, 0).slice(0, 500);
  } catch {
    return "Order failed";
  }
}

function friendlyEventType(eventType: string): string {
  return eventType
    .replace(/^MILESTONE\d+_/, "")
    .replace(/^TRADE_/, "")
    .replaceAll("_", " ")
    .trim();
}

function isTradeEvent(eventType: string, kind: "opened" | "closed" | "skip" | "failed"): boolean {
  const map = {
    opened: ["TRADE_POSITION_OPENED", "MILESTONE2_POSITION_OPENED"],
    closed: ["TRADE_POSITION_CLOSED", "MILESTONE2_POSITION_CLOSED"],
    skip: ["TRADE_SKIP_OPEN", "MILESTONE2_SKIP_OPEN"],
    failed: ["TRADE_OPEN_FAILED", "TRADE_CLOSE_FAILED", "MILESTONE2_OPEN_FAILED", "MILESTONE2_CLOSE_FAILED"],
  } as const;
  return (map[kind] as readonly string[]).includes(eventType);
}

export function tradeRowActionKind(row: TradingActivityRow): "entry" | "exit" | "skip" | "failed" | "other" {
  if (isTradeEvent(row.event_type, "opened")) return "entry";
  if (isTradeEvent(row.event_type, "closed")) return "exit";
  if (isTradeEvent(row.event_type, "skip")) return "skip";
  if (isTradeEvent(row.event_type, "failed")) return "failed";
  return "other";
}

export function tradeRowSide(row: TradingActivityRow): "LONG" | "SHORT" | "" {
  const p = row.payload as Record<string, unknown>;
  const raw = String(p.side ?? "").trim().toUpperCase();
  if (raw === "LONG" || raw === "SHORT") return raw;
  return "";
}

function rejectedOrderId(payload: Record<string, unknown>): unknown {
  const err = payload.error;
  if (!err || typeof err !== "object") return undefined;

  const e = err as Record<string, unknown>;
  const statusPayload =
    e.order_status_payload && typeof e.order_status_payload === "object"
      ? (e.order_status_payload as Record<string, unknown>)
      : null;

  return e.order_id ?? statusPayload?.orderId ?? statusPayload?.order_id ?? statusPayload?.exchangeOrderId;
}

/** Human-readable action + pill CSS class for styling */
export function tradingRowPresentation(row: TradingActivityRow): {
  actionLabel: string;
  pillClass: string;
} {
  if (row.event_type === "TRADE_OPEN_REQUEST") {
    return { actionLabel: "POST ORDER", pillClass: "trade-skip" };
  }
  if (isTradeEvent(row.event_type, "opened")) {
    return { actionLabel: "OPEN - BUY", pillClass: "trade-entry" };
  }
  if (isTradeEvent(row.event_type, "closed")) {
    return { actionLabel: "CLOSE - SELL", pillClass: "trade-exit" };
  }
  if (row.event_type === "TRADE_CLOSE_FAILED" || row.event_type === "MILESTONE2_CLOSE_FAILED") {
    return { actionLabel: "CLOSE - SELL", pillClass: "trade-exit" };
  }
  if (isTradeEvent(row.event_type, "skip")) {
    return { actionLabel: "SKIP ENTRY", pillClass: "trade-skip" };
  }
  if (isTradeEvent(row.event_type, "failed")) {
    return { actionLabel: "REJECTED FAILED", pillClass: "step-fail" };
  }
  switch (row.event_type) {
    default:
      return { actionLabel: friendlyEventType(row.event_type), pillClass: "" };
  }
}

export function isMinimalTradeAuditPayload(p: Record<string, unknown>): boolean {
  const k = new Set(Object.keys(p));
  const base = ["entry_time_utc", "tier_at_entry", "risk_budget_inr", "equity_mtm_inr", "r_multiple"];
  if (!base.every((key) => k.has(key))) return false;
  if (k.has("symbol")) return false;
  const allowedExtra = new Set([
    "reason",
    "entry_level_price",
    "exit_level_price",
    "signal_level_source",
    "signal_level_symbol",
    "signal_level_time_utc",
    "net_day_pnl_inr",
  ]);
  const extra = [...k].filter((key) => !base.includes(key));
  return extra.every((key) => allowedExtra.has(key));
}

export function tradingRowCells(row: TradingActivityRow) {
  const p = row.payload;
  const minimal = isMinimalTradeAuditPayload(p as Record<string, unknown>);
  const pRec = p as Record<string, unknown>;
  const req = pRec.request && typeof pRec.request === "object" ? (pRec.request as Record<string, unknown>) : null;
  const notes = row.event_type === "TRADE_OPEN_REQUEST"
    ? `exchange=${fmt(req?.exchange)} | product=${fmt(req?.product)} | broker=${fmt(pRec.broker)}`
    : isTradeEvent(row.event_type, "closed")
    ? formatExitReason(p.reason)
    : isTradeEvent(row.event_type, "skip")
      ? (String(pRec.reason ?? "") === "no_option_symbol"
        ? formatNoOptionSymbolDetail(pRec)
        : formatExitReason(p.reason))
      : isTradeEvent(row.event_type, "failed")
        ? formatFailedError(pRec)
        : fmt(p.lot_sizing_reason);
  const notesIsJson =
    isTradeEvent(row.event_type, "failed") &&
    (notes.includes("{") || notes.length > 120);

  const displayTime = new Date(row.event_time).toLocaleString();
  const entryIso = typeof p.entry_time_utc === "string" ? p.entry_time_utc : null;
  const entryAtLabel = entryIso
    ? new Date(entryIso).toLocaleString()
    : null;

  return {
    time: displayTime,
    entryAtLabel,
    symbol: minimal ? "NIFTY" : fmt(p.symbol),
    side: minimal ? MISSING : fmt(p.side),
    option: minimal ? MISSING : fmt(p.option_tradingsymbol ?? p.option),
    lots: minimal ? MISSING : fmt(p.quantity_lots),
    contracts: minimal ? MISSING : fmt(p.quantity_contracts),
    orderId: minimal ? MISSING : fmt(p.order_id ?? rejectedOrderId(pRec)),
    dryRun: minimal ? MISSING : fmt(p.dry_run),
    tier: fmt(p.tier_at_entry),
    pnl: minimal ? MISSING : fmtMoney(p.realized_pnl_inr),
    netDayPnl: minimal ? MISSING : fmtMoney(p.net_day_pnl_inr),
    rMultiple: fmtR(p.r_multiple),
    riskBudget: fmtMoney(p.risk_budget_inr),
    equityMtm: fmtMoney(p.equity_mtm_inr),
    signalLevelPx: isTradeEvent(row.event_type, "closed")
      ? minimal
        ? fmtMoney(p.exit_level_price)
        : fmtMoney(p.exit_level_price)
      : minimal
        ? fmtMoney(p.entry_level_price)
        : fmtMoney(p.entry_level_price),
    avgPx: isTradeEvent(row.event_type, "closed")
      ? minimal
        ? MISSING
        : fmtMoney(p.avg_exit_price_inr)
      : minimal
        ? MISSING
        : fmtMoney(p.avg_entry_price_inr),
    notes,
    notesIsJson,
    showEntryAt:
      isTradeEvent(row.event_type, "closed") &&
      entryAtLabel !== null &&
      entryAtLabel !== displayTime,
  };
}
