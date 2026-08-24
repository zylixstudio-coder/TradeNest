import type { SystemEvent } from "../types";

function prettyKey(key: string): string {
  return key.replaceAll("_", " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

function formatPayloadValue(value: unknown): string {
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "number") return Number.isInteger(value) ? `${value}` : value.toFixed(2);
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

function isMinimalTradePayload(p: Record<string, unknown>): boolean {
  return (
    typeof p.entry_time_utc === "string" &&
    p.tier_at_entry != null &&
    typeof p.risk_budget_inr === "number" &&
    typeof p.equity_mtm_inr === "number" &&
    !("symbol" in p)
  );
}

export function eventFields(event: SystemEvent): Array<{ label: string; value: string }> {
  const payload = event.payload ?? {};

  if (event.event_type === "REGIME_CLASSIFIED") {
    return [
      { label: "Symbol", value: formatPayloadValue(payload.symbol ?? "-") },
      { label: "Tier", value: formatPayloadValue(payload.tier ?? "-") },
      { label: "Direction", value: formatPayloadValue(payload.macro_direction ?? "-") },
      { label: "Confirmed", value: formatPayloadValue(payload.confirmation_passed ?? false) },
    ];
  }

  if (event.event_type === "DATA_SYNC") {
    return [
      { label: "Symbol", value: formatPayloadValue(payload.symbol ?? "-") },
      { label: "Timeframe", value: formatPayloadValue(payload.timeframe ?? "-") },
      { label: "Candles", value: formatPayloadValue(payload.candles_synced ?? "-") },
      { label: "Gaps", value: formatPayloadValue(payload.gaps ?? "-") },
      { label: "Latency Sec", value: formatPayloadValue(payload.late_seconds ?? "-") },
    ];
  }

  if (event.event_type === "REGIME_CYCLE_COMPLETED") {
    return [
      { label: "Cycle Time", value: formatPayloadValue(payload.cycle_time ?? "-") },
      { label: "Symbols", value: formatPayloadValue(payload.symbols ?? "-") },
    ];
  }

  if (event.event_type === "TRADE_POSITION_CLOSED" || event.event_type === "MILESTONE2_POSITION_CLOSED") {
    const p = payload as Record<string, unknown>;
    if (isMinimalTradePayload(p)) {
      return [
        { label: "Entry time (UTC)", value: formatPayloadValue(p.entry_time_utc) },
        { label: "Tier", value: formatPayloadValue(p.tier_at_entry) },
        { label: "Entry level", value: formatPayloadValue(p.entry_level_price ?? "-") },
        { label: "Signal source", value: formatPayloadValue(p.signal_level_source ?? "-") },
        { label: "Signal snapshot", value: formatPayloadValue(p.signal_level_time_utc ?? "-") },
        { label: "Exit level", value: formatPayloadValue(p.exit_level_price ?? "-") },
        { label: "Risk budget INR", value: formatPayloadValue(p.risk_budget_inr) },
        { label: "R multiple", value: formatPayloadValue(p.r_multiple ?? "-") },
        { label: "Net day PnL INR", value: formatPayloadValue(p.net_day_pnl_inr ?? "-") },
        { label: "Equity MTM INR", value: formatPayloadValue(p.equity_mtm_inr) },
      ];
    }
    return [
      { label: "Symbol", value: formatPayloadValue(payload.symbol ?? "-") },
      { label: "Reason", value: formatPayloadValue(payload.reason ?? "-") },
      { label: "Entry level", value: formatPayloadValue(payload.entry_level_price ?? "-") },
      { label: "Signal source", value: formatPayloadValue(payload.signal_level_source ?? "-") },
      { label: "Signal snapshot", value: formatPayloadValue(payload.signal_level_time_utc ?? "-") },
      { label: "Exit level", value: formatPayloadValue(payload.exit_level_price ?? "-") },
      { label: "R multiple", value: formatPayloadValue(payload.r_multiple ?? "-") },
      { label: "Risk budget INR", value: formatPayloadValue(payload.risk_budget_inr ?? "-") },
      { label: "PnL INR", value: formatPayloadValue(payload.realized_pnl_inr ?? "-") },
      { label: "Net day PnL INR", value: formatPayloadValue(payload.net_day_pnl_inr ?? "-") },
      { label: "Equity MTM INR", value: formatPayloadValue(payload.equity_mtm_inr ?? "-") },
    ];
  }

  if (event.event_type === "TRADE_POSITION_OPENED" || event.event_type === "MILESTONE2_POSITION_OPENED") {
    const p = payload as Record<string, unknown>;
    if (isMinimalTradePayload(p)) {
      return [
        { label: "Entry time (UTC)", value: formatPayloadValue(p.entry_time_utc) },
        { label: "Tier", value: formatPayloadValue(p.tier_at_entry) },
        { label: "Entry level", value: formatPayloadValue(p.entry_level_price ?? "-") },
        { label: "Signal source", value: formatPayloadValue(p.signal_level_source ?? "-") },
        { label: "Signal snapshot", value: formatPayloadValue(p.signal_level_time_utc ?? "-") },
        { label: "Risk budget INR", value: formatPayloadValue(p.risk_budget_inr) },
        { label: "R multiple", value: formatPayloadValue(p.r_multiple ?? "-") },
        { label: "Equity MTM INR", value: formatPayloadValue(p.equity_mtm_inr) },
      ];
    }
    return [
      { label: "Symbol", value: formatPayloadValue(payload.symbol ?? "-") },
      { label: "Option", value: formatPayloadValue(payload.option ?? "-") },
      { label: "Lots", value: formatPayloadValue(payload.quantity_lots ?? "-") },
      { label: "Tier", value: formatPayloadValue(payload.tier_at_entry ?? "-") },
      { label: "Entry level", value: formatPayloadValue(payload.entry_level_price ?? "-") },
      { label: "Signal source", value: formatPayloadValue(payload.signal_level_source ?? "-") },
      { label: "Signal snapshot", value: formatPayloadValue(payload.signal_level_time_utc ?? "-") },
      { label: "Sizing", value: formatPayloadValue(payload.lot_sizing_reason ?? "-") },
      { label: "Dry run", value: formatPayloadValue(payload.dry_run ?? false) },
    ];
  }

  if (
    event.event_type === "DHAN_ORDER_POSTBACK" ||
    event.event_type === "DHAN_ORDER_TRADED" ||
    event.event_type === "DHAN_ORDER_REJECTED" ||
    event.event_type === "DHAN_POSTBACK"
  ) {
    return [
      { label: "Order ID", value: formatPayloadValue(payload.order_id ?? "-") },
      { label: "Status", value: formatPayloadValue(payload.order_status ?? "-") },
      { label: "Symbol", value: formatPayloadValue(payload.trading_symbol ?? "-") },
      { label: "Side", value: formatPayloadValue(payload.transaction_type ?? "-") },
      { label: "Filled", value: formatPayloadValue(payload.filled_qty ?? "-") },
      { label: "Avg price", value: formatPayloadValue(payload.average_traded_price ?? "-") },
    ];
  }

  if (event.event_type === "BOT_CYCLE_FSM") {
    return [
      { label: "States", value: formatPayloadValue(payload.states ?? []) },
      {
        label: "Drawdown %",
        value: formatPayloadValue(payload.drawdown_pct != null ? (payload.drawdown_pct as number) * 100 : "-"),
      },
      { label: "Daily lock", value: formatPayloadValue(payload.daily_lock ?? false) },
      { label: "Open positions", value: formatPayloadValue(payload.open_positions ?? "-") },
    ];
  }

  return Object.entries(payload)
    .slice(0, 6)
    .map(([key, value]) => ({ label: prettyKey(key), value: formatPayloadValue(value) }));
}
