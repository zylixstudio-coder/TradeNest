export type TradingActivityRow = {
  id: number;
  event_type: string;
  event_time: string;
  payload: Record<string, unknown>;
};

export type TradeChartBar = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
};

export type TradeChartMarker = {
  time: string;
  price: number;
  kind: "buy" | "sell";
  side: string;
  lots: number;
  option: string | null;
  position_id: number;
  exit_reason?: string | null;
  realized_pnl_inr?: number | null;
};

export type TradeChartResponse = {
  symbol: string;
  session_date?: string;
  session_start_utc: string;
  session_end_utc?: string;
  timeframe?: string;
  bars: TradeChartBar[];
  markers: TradeChartMarker[];
  last_close: number | null;
  bar_count: number;
  marker_count: number;
  has_more_history?: boolean;
  earliest_bar_time_utc?: string | null;
};

export type TradeChartPoint = {
  time: string;
  label: string;
  barIndex: number;
  close: number;
  high: number;
  low: number;
  buyMarker: number | null;
  sellMarker: number | null;
  buyMeta: TradeChartMarker | null;
  sellMeta: TradeChartMarker | null;
};

export type Page = "dashboard" | "events" | "signal_preview" | "signal_logs" | "trade_log";

export type BrokerProvider = "kite" | "dhan" | "upstox";

export type HealthResponse = {
  status: string;
  loop_enabled: boolean;
  symbols: string[];
  broker?: {
    provider: BrokerProvider;
    enabled: boolean;
    dry_run: boolean;
    api_base_url?: string;
    hft_base_url?: string;
    client_id_set?: boolean;
    api_key_set?: boolean;
  };
};

export type InstrumentTimeframeSetting = {
  symbol: string;
  use_4h_macro: boolean;
  use_2h_macro: boolean;
  use_1h_macro: boolean;
  use_1d_macro: boolean;
  use_4h: boolean;
  use_2h: boolean;
  use_1h: boolean;
  use_15m: boolean;
  use_10m: boolean;
  use_1m: boolean;
  trade_enabled: boolean;
  use_fixed_stop_loss: boolean;
  fixed_stop_loss_pct: number;
  use_fixed_target_price: boolean;
  fixed_target_price_pct: number;
  theta_flat_exit_minutes: number | null;
  theta_flat_exit_max_r: number | null;
  universal_under_half_r_wait_minutes: number | null;
  universal_under_half_r_min_r: number | null;
  base_atr_timeframe: "5m" | "10m";
  updated_at: string | null;
};

export type InstrumentTimeframeSettingsResponse = {
  symbols: string[];
  settings: InstrumentTimeframeSetting[];
};

export type SignalPreviewStepRow = { key: string; passed: boolean; detail: string };

export type SignalPreviewResponse = {
  symbol: string;
  regime_snapshot_time: string;
  all_passed: boolean;
  proposed_side: string | null;
  atr_5m: number | null;
  atr_entry?: number | null;
  entry_timeframe?: string;
  time_risk_multiplier: number;
  time_band: string;
  daily_risk_multiplier: number;
  effective_risk_fraction: number | null;
  max_stop_atr_cap: number | null;
  trade_plan: Record<string, unknown> | null;
  selected_option_tradingsymbol?: string | null;
  steps: SignalPreviewStepRow[];
  note: string;
  trade_strike_mode?: string;
  /** @deprecated use trade_strike_mode */
  milestone2_strike_mode?: string;
  ledger_trades_today?: number;
  ledger_open_trades?: number;
  ledger_loss_trades_today?: number;
  ledger_exposure_pct?: number;
  ledger_day_pnl_pct?: number;
  consecutive_red_days?: number;
};

export type StatusResponse = {
  loop_running: boolean;
  state: string;
  broker?: {
    provider: BrokerProvider;
    enabled: boolean;
    dry_run: boolean;
  };
  risk_limits?: { max_trades_per_day?: number };
  milestone3_fsm?: {
    last_cycle_states: string[];
    last_equity_mtm_inr: number | null;
    last_peak_equity_inr: number | null;
    last_drawdown_pct: number | null;
  } | null;
  last_event: { type: string; time: string; payload: Record<string, unknown> } | null;
};

export type KiteAuthStatus = {
  token_present: boolean;
  token_source: "database" | "runtime" | "config" | "missing";
  updated_at_utc: string | null;
  token_valid: boolean;
  token_validation_error: string | null;
  token_validated_at_utc: string | null;
  redirect_url: string;
  oauth_callback_url: string;
  api_key_present: boolean;
  api_secret_present: boolean;
};

export type UpstoxAuthStatus = {
  token_present: boolean;
  token_source: "runtime" | "config" | "missing";
  updated_at_utc: string | null;
  api_key_present: boolean;
  api_base_url: string;
  hft_base_url: string;
};

export type PositionSnapshot = {
  id: number;
  symbol: string;
  side: string;
  status: string;
  tier_at_entry: string;
  entry_time_utc: string;
  entry_underlying_price: number;
  quantity_lots: number;
  initial_stop_price: number;
  current_stop_price: number;
  target_price: number;
  risk_per_unit: number;
  option_tradingsymbol: string | null;
  avg_entry_price_inr: number | null;
  avg_exit_price_inr: number | null;
  exit_reason: string | null;
  closed_at_utc: string | null;
  realized_pnl_inr: number | null;
  net_day_pnl_inr?: number | null;
  trailing_armed: boolean;
  r_multiple?: number | null;
  entry_tk_bias?: string | null;
};

export type RegimeResponse = {
  symbol: string;
  snapshot_time: string;
  tier: string;
  macro_direction: string;
  confirmation_passed: boolean;
  details: {
    atr_5m?: number | null;
    atr_entry?: number | null;
    entry_timeframe?: string;
    atr_10m?: number | null;
    tier_atr?: number | null;
    tier_atr_source?: string;
    tier_reason?: string;
    timeframe_policy?: {
      use_4h_macro: boolean;
      use_2h_macro: boolean;
      use_1h_macro: boolean;
      use_1d_macro: boolean;
      use_4h: boolean;
      use_2h: boolean;
      use_1h: boolean;
      use_15m: boolean;
      use_10m: boolean;
      use_1m: boolean;
    };
    close_4h_last?: number;
    close_4h_prev?: number;
    close_2h_last?: number;
    close_2h_prev?: number;
    close_1h_last?: number;
    close_1h_prev?: number;
    close_1d_last?: number;
    close_1d_prev?: number;
    close_15m_last?: number;
    close_15m_prev?: number;
    close_10m_last?: number;
    close_10m_prev?: number;
    close_1m_last?: number;
    close_1m_prev?: number;
    macro_source?: string;
    macro_4h?: string;
    macro_1h?: string;
    macro_2h?: string;
    macro_1d?: string;
    macro_15m?: string;
    macro_10m?: string;
    macro_1m?: string;
    confirm_4h?: boolean;
    confirm_1h?: boolean;
    confirm_2h?: boolean;
    confirm_15m?: boolean;
    confirm_10m?: boolean;
    confirm_1m?: boolean;
    "1h_alignment_passed"?: boolean;
    two_hour_alignment_passed?: boolean;
    fifteen_min_alignment_passed?: boolean;
    ten_min_alignment_passed?: boolean;
    one_min_alignment_passed?: boolean;
    four_hour_alignment_passed?: boolean;
    one_day_alignment_passed?: boolean;
    ichimoku?: { tenkan: number; kijun: number; senkou_a: number; senkou_b: number };
    reason?: string;
    have_5m?: number;
    have_1h?: number;
    need_5m?: number;
  };
};

export type SystemEvent = { id: number; event_type: string; event_time: string; payload: Record<string, unknown> };
