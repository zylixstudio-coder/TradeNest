import type { RegimeResponse } from "../types";

type ConfirmationLayer = {
  tf: "4h" | "2h" | "1h" | "15m" | "10m" | "1m";
  label: string;
  useKey: "use_4h" | "use_2h" | "use_1h" | "use_15m" | "use_10m" | "use_1m";
  passKey:
    | "four_hour_alignment_passed"
    | "two_hour_alignment_passed"
    | "1h_alignment_passed"
    | "fifteen_min_alignment_passed"
    | "ten_min_alignment_passed"
    | "one_min_alignment_passed";
  macroKey: "macro_4h" | "macro_2h" | "macro_1h" | "macro_15m" | "macro_10m" | "macro_1m";
  confirmKey: "confirm_4h" | "confirm_2h" | "confirm_1h" | "confirm_15m" | "confirm_10m" | "confirm_1m";
};

type MacroTimeframe = "4h" | "2h" | "1h" | "1d";

const TIER_REASON_LABELS: Record<string, string> = {
  macro_range: "macro range",
  confirmation_failed: "confirmation failed",
  base_atr_missing: "base ATR missing",
  "5m_atr_missing": "5m ATR missing",
  "10m_atr_missing": "10m ATR missing",
  tier_1_threshold_passed: "tier threshold passed",
  tier_2_threshold_not_met: "confirmed trend below tier threshold",
};

const MACRO_FIELDS: Record<
  MacroTimeframe,
  {
    title: string;
    lastKey: "close_4h_last" | "close_2h_last" | "close_1h_last" | "close_1d_last";
    prevKey: "close_4h_prev" | "close_2h_prev" | "close_1h_prev" | "close_1d_prev";
  }
> = {
  "4h": { title: "4H macro", lastKey: "close_4h_last", prevKey: "close_4h_prev" },
  "2h": { title: "2H macro", lastKey: "close_2h_last", prevKey: "close_2h_prev" },
  "1h": { title: "1H macro", lastKey: "close_1h_last", prevKey: "close_1h_prev" },
  "1d": { title: "1D macro", lastKey: "close_1d_last", prevKey: "close_1d_prev" },
};

const CONFIRMATION_LAYERS: ConfirmationLayer[] = [
  {
    tf: "4h",
    label: "4H",
    useKey: "use_4h",
    passKey: "four_hour_alignment_passed",
    macroKey: "macro_4h",
    confirmKey: "confirm_4h",
  },
  {
    tf: "2h",
    label: "2H",
    useKey: "use_2h",
    passKey: "two_hour_alignment_passed",
    macroKey: "macro_2h",
    confirmKey: "confirm_2h",
  },
  {
    tf: "1h",
    label: "1H",
    useKey: "use_1h",
    passKey: "1h_alignment_passed",
    macroKey: "macro_1h",
    confirmKey: "confirm_1h",
  },
  {
    tf: "15m",
    label: "15m",
    useKey: "use_15m",
    passKey: "fifteen_min_alignment_passed",
    macroKey: "macro_15m",
    confirmKey: "confirm_15m",
  },
  {
    tf: "10m",
    label: "10m",
    useKey: "use_10m",
    passKey: "ten_min_alignment_passed",
    macroKey: "macro_10m",
    confirmKey: "confirm_10m",
  },
  {
    tf: "1m",
    label: "1m",
    useKey: "use_1m",
    passKey: "one_min_alignment_passed",
    macroKey: "macro_1m",
    confirmKey: "confirm_1m",
  },
];

function layerEnabled(regime: RegimeResponse, layer: ConfirmationLayer): boolean {
  const policy = regime.details.timeframe_policy;
  if (policy) {
    return Boolean(policy[layer.useKey]);
  }
  return Boolean(regime.details[layer.passKey] != null || regime.details[layer.macroKey] != null);
}

function layerStatusText(passed: boolean): string {
  return passed ? "aligned" : "not aligned";
}

function formatTierReason(reason?: string): string | null {
  if (!reason) return null;
  return TIER_REASON_LABELS[reason] ?? reason.replaceAll("_", " ");
}

function formatTierAtrSource(source?: string): string | null {
  if (!source) return null;
  if (source === "5m") return "5m";
  if (source === "10m") return "10m";
  if (source === "5m_missing") return "5m missing";
  if (source === "10m_missing") return "10m missing";
  return source.replaceAll("_", " ");
}

function resolveMacroTimeframe(regime: RegimeResponse): MacroTimeframe {
  const raw = regime.details.macro_source?.split("_")[0]?.toLowerCase();
  if (raw === "4h" || raw === "2h" || raw === "1h" || raw === "1d") {
    return raw;
  }
  if (regime.details.close_4h_last != null) return "4h";
  if (regime.details.close_2h_last != null) return "2h";
  if (regime.details.close_1h_last != null) return "1h";
  return "1d";
}

export function DirectionBadge({ direction }: { direction: string }) {
  const key = direction.toUpperCase();
  const cls =
    key === "BULLISH" ? "direction-bullish" : key === "BEARISH" ? "direction-bearish" : "direction-range";
  return <span className={`pill direction-pill ${cls}`}>{direction}</span>;
}

export function ConfirmBadge({ passed }: { passed: boolean }) {
  return (
    <span className={`pill confirm-pill ${passed ? "confirm-yes" : "confirm-no"}`}>{passed ? "Yes" : "No"}</span>
  );
}

export function IchimokuDetailRow({ regime }: { regime: RegimeResponse }) {
  const macroTf = resolveMacroTimeframe(regime);
  const macroFields = MACRO_FIELDS[macroTf];
  const last = regime.details[macroFields.lastKey];
  const prev = regime.details[macroFields.prevKey];
  const enabledLayers = CONFIRMATION_LAYERS.filter((layer) => layer.tf !== macroTf && layerEnabled(regime, layer));
  const tierAtr = regime.details.tier_atr;
  const tierAtrSource = regime.details.tier_atr_source;
  const tierAtrSourceLabel = formatTierAtrSource(tierAtrSource);
  const tierReason = formatTierReason(regime.details.tier_reason);
  if (last == null || prev == null) {
    if (enabledLayers.length === 0 && !regime.details.reason) return null;
  }

  return (
    <tr className="regime-detail-row">
      <td colSpan={7}>
        <div className="ichimoku-strip">
          {last != null && prev != null ? (
            <span className="ichimoku-chip">
              <strong>{macroFields.title}</strong> last {Number(last).toFixed(1)} vs prior {Number(prev).toFixed(1)}
            </span>
          ) : null}
          <span
            className={`ichimoku-chip ${tierAtr == null ? "ichimoku-chip--fail" : "ichimoku-chip--pass"}`}
            title={tierAtrSource ?? undefined}
          >
            <strong>Tier ATR</strong>
            {tierAtr != null
              ? `${Number(tierAtr).toFixed(2)} (${tierAtrSourceLabel ?? "base ATR"})`
              : `${tierAtrSourceLabel ?? "base ATR"} unavailable`}
          </span>
          {tierReason && regime.tier === "TIER_3" ? (
            <span className="ichimoku-chip ichimoku-reason">
              <strong>Tier reason</strong>
              {tierReason}
            </span>
          ) : null}
          {regime.details.reason ? (
            <span className="ichimoku-chip ichimoku-reason">{String(regime.details.reason)}</span>
          ) : null}
        </div>
        {enabledLayers.length > 0 ? (
          <div className="ichimoku-strip ichimoku-strip--layers">
            {enabledLayers.map((layer) => {
              const passed = Boolean(regime.details[layer.passKey]);
              const macroValue = regime.details[layer.macroKey];
              const confirmValue = regime.details[layer.confirmKey];
              const titleParts = [
                `macro: ${macroValue ?? "n/a"}`,
                `confirm: ${confirmValue ?? "n/a"}`,
              ];
              return (
                <span
                  key={layer.label}
                  className={`ichimoku-chip ${passed ? "ichimoku-chip--pass" : "ichimoku-chip--fail"}`}
                  title={titleParts.join(" | ")}
                >
                  <strong>{layer.label}</strong>
                  {layerStatusText(passed)}
                </span>
              );
            })}
          </div>
        ) : null}
      </td>
    </tr>
  );
}
