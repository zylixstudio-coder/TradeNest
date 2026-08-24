import type { TradeChartResponse } from "../types";

/** Normalize API payloads so UI never reads `.length` on undefined. */

export function asArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? value : [];
}

/** Health may return `symbols` as string (legacy) or string[]. */
export function normalizeSymbolList(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.filter((s): s is string => typeof s === "string" && s.length > 0);
  }
  if (typeof value === "string" && value.trim()) {
    return value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }
  return [];
}

export function normalizeChartResponse(data: TradeChartResponse): TradeChartResponse {
  const bars = Array.isArray(data.bars) ? data.bars : [];
  const markers = Array.isArray(data.markers) ? data.markers : [];
  return {
    ...data,
    bars,
    markers,
    bar_count: typeof data.bar_count === "number" ? data.bar_count : bars.length,
    marker_count: typeof data.marker_count === "number" ? data.marker_count : markers.length,
  };
}
