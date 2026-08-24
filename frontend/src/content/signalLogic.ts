/** User-facing copy aligned with backend Version 1 rules (regime_engine, entry_stack). */

export type LogicBlock = {
  id: string;
  title: string;
  color: string;
  summary: string;
  bullets: string[];
  formula?: string;
};

export const REGIME_LOGIC: LogicBlock[] = [
  {
    id: "macro",
    title: "Macro direction (selected higher TF)",
    color: "#6366f1",
    summary:
      "Uses the latest closed 4H, 2H, 1H, or 1D candle vs the previous close, based on the selected macro toggle.",
    bullets: [
      "Macro toggles: V1_USE_4H_MACRO, V1_USE_2H_MACRO, V1_USE_1H_MACRO, V1_USE_1D_MACRO",
      "Main macro priority: 4H, then 2H, then 1H, then 1D",
      "Last selected-TF close > prior close -> BULLISH",
      "Last selected-TF close < prior close -> BEARISH",
      "Equal closes -> RANGE",
    ],
    formula: "Compared on the active chart symbol.",
  },
  {
    id: "confirm",
    title: "Multi-timeframe confirmation (policy)",
    color: "#0ea5e9",
    summary:
      "The selected macro source must be confirmed by the enabled timeframes (4H / 2H / 1H / 15M / 10M / 1M).",
    bullets: [
      "Macro and confirmation toggles are separate",
      "4H, 2H, 1H, or 1D can be the macro source; enabled confirmation TFs must agree",
      "NIFTY default: 4H + 1H + 15m on; 2H / 10m / 1m off",
      "SENSEX default: 4H + 1H + 15m on; 2H / 10m / 1m off",
      "GOLD default: 4H + 1H + 15m on; 2H / 10m / 1m off",
      "GOLD MINI default: 4H + 1H + 15m on; 2H / 10m / 1m off",
      "RANGE macro -> confirmation is No",
      "V1_USE_15M=false also disables htf_15m_alignment entry gate",
    ],
    formula: "Confirm = Yes only when every enabled lower TF stair-steps with macro.",
  },
  {
    id: "tier",
    title: "Tier (T1 / T2 / T3)",
    color: "#f59e0b",
    summary: "Combines the selected macro TF, confirmation, and the selected base ATR timeframe.",
    bullets: [
      "No confirmation or RANGE -> TIER_3 (no directional entries)",
      "Confirmed trend + selected base ATR(14) >= ~1.2 (engine threshold) -> TIER_1",
      "The base ATR source is chosen per instrument as 5m or 10m",
      "Otherwise confirmed trend -> TIER_2",
    ],
  },
  {
    id: "atr",
    title: "ATR on dashboard (5m, period 14)",
    color: "#10b981",
    summary:
      "Average True Range on five-minute candles - typical index point move per bar. Used for stop caps and ATR expansion gate.",
    bullets: [
      "Shown in Live Regime Signals as atr_5m",
      "Entry stack requires ATR expansion vs recent average",
    ],
    formula: "ATR(14) on closed 5m OHLC.",
  },
];

export const ENTRY_STACK: LogicBlock[] = [
  {
    id: "stack",
    title: "Entry stack (live / Signal checklist)",
    color: "#8b5cf6",
    summary:
      "Active gates must pass before a new trade is considered. BOS and barrier checks are temporarily disabled.",
    bullets: [
      "1. Regime: Tier 1 or 2, Confirm Yes, macro BULLISH or BEARISH",
      "2. Session: inside regular hours; time risk band (opening / midday / closing)",
      "3. ATR expansion: current entry-timeframe ATR >= mean of prior rolling ATR readings",
      "4. 15m alignment (htf_15m_alignment): last closed 15m close vs prior - LONG needs up bar, SHORT needs down (V1_REQUIRE_15M_ALIGNMENT)",
      "5. Limits: exposure, max trades/day, open trades, daily loss cap, loss trades",
    ],
  },
  {
    id: "risk",
    title: "Risk sizing (after stack passes)",
    color: "#ec4899",
    summary: "Effective risk fraction scales position size.",
    bullets: [
      "Base: ~2% / 1.75% / 1.25% of equity by tier",
      "x time multiplier (e.g. midday 0.7x)",
      "x red-day multiplier (0.75x / 0.6x after losing sessions)",
    ],
    formula: "Lots ~= (equity x effective risk) / (risk per unit x lot size).",
  },
];

export const DASHBOARD_FIELD_HELP: Record<string, string> = {
  symbol: "NIFTY / SENSEX / GOLD / GOLD MINI = supported trading symbols.",
  tier: "T1 strongest trend context; T3 range / no directional entries.",
  direction: "Selected macro timeframe (4H / 2H / 1H / 1D) from the last closed bar vs prior bar.",
  atr: "ATR(14) on latest closed 5m bar (index points).",
  atr10: "Selected base ATR timeframe (5m or 10m). Used for tier strength.",
  tier_reason: "Why the regime landed on its current tier.",
  confirm:
    "Confirmation toggles: V1_USE_4H / V1_USE_2H / V1_USE_1H / V1_USE_15M / V1_USE_10M / V1_USE_1M. Macro toggles are separate.",
  updated: "UTC snapshot time of last regime classification.",
};
