import type { CandlestickData, LineData, SeriesMarker, Time, UTCTimestamp } from "lightweight-charts";
import { isUTCTimestamp } from "lightweight-charts";

import type { TradeChartBar, TradeChartMarker, TradeChartPoint, TradeChartResponse } from "../types";

/** NSE session display timezone (matches backend APP_TIMEZONE). */
export const CHART_DISPLAY_TIMEZONE = "Asia/Kolkata";

/** Full NIFTY index price (e.g. 23,609.35) — avoids 4-digit truncation on a narrow axis. */
export function formatNiftyPrice(price: number): string {
  if (!Number.isFinite(price)) return "—";
  return price.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

const istTimeFmt = new Intl.DateTimeFormat("en-IN", {
  timeZone: CHART_DISPLAY_TIMEZONE,
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const istDateTimeFmt = new Intl.DateTimeFormat("en-IN", {
  timeZone: CHART_DISPLAY_TIMEZONE,
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

export function formatChartTime(iso: string, opts?: { showDate?: boolean }): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return opts?.showDate ? istDateTimeFmt.format(d) : istTimeFmt.format(d);
}

/** Format lightweight-charts Time as IST wall clock (HH:mm or with date). */
export function lwTimeToIstLabel(time: Time, opts?: { showDate?: boolean }): string {
  if (!isUTCTimestamp(time)) return "";
  const d = new Date(time * 1000);
  if (Number.isNaN(d.getTime()) || time < 1_000_000_000) return "";
  return opts?.showDate ? istDateTimeFmt.format(d) : istTimeFmt.format(d);
}

export function buildTradeChartPoints(
  bars: TradeChartResponse["bars"],
  markers: TradeChartMarker[],
): TradeChartPoint[] {
  const showDate =
    bars.length >= 2 &&
    new Date(bars[0].time).toDateString() !== new Date(bars[bars.length - 1].time).toDateString();

  const points: TradeChartPoint[] = bars.map((bar, idx) => ({
    time: bar.time,
    label: formatChartTime(bar.time, { showDate }),
    barIndex: idx,
    close: bar.close,
    high: bar.high,
    low: bar.low,
    buyMarker: null,
    sellMarker: null,
    buyMeta: null,
    sellMeta: null,
  }));

  if (!points.length) return points;

  for (const marker of markers) {
    const target = new Date(marker.time).getTime();
    let bestIdx = 0;
    let bestDiff = Number.POSITIVE_INFINITY;
    points.forEach((point, idx) => {
      const diff = Math.abs(new Date(point.time).getTime() - target);
      if (diff < bestDiff) {
        bestDiff = diff;
        bestIdx = idx;
      }
    });
    if (marker.kind === "buy") {
      points[bestIdx].buyMarker = marker.price;
      points[bestIdx].buyMeta = marker;
    } else {
      points[bestIdx].sellMarker = marker.price;
      points[bestIdx].sellMeta = marker;
    }
  }

  return points;
}

export function toChartUnixTime(iso: string): UTCTimestamp | null {
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms) || ms < 1_000_000_000_000) return null;
  return Math.floor(ms / 1000) as UTCTimestamp;
}

export function nearestBarTime(bars: TradeChartBar[], markerTime: string): Time | null {
  if (!bars.length) return toChartUnixTime(markerTime);
  const target = new Date(markerTime).getTime();
  let best = bars[0];
  let bestDiff = Math.abs(new Date(best.time).getTime() - target);
  for (const bar of bars) {
    const diff = Math.abs(new Date(bar.time).getTime() - target);
    if (diff < bestDiff) {
      bestDiff = diff;
      best = bar;
    }
  }
  return toChartUnixTime(best.time);
}

export function barsToLineData(bars: TradeChartBar[]): LineData<Time>[] {
  const byTime = new Map<number, LineData<Time>>();
  for (const bar of bars) {
    const time = toChartUnixTime(bar.time);
    if (time == null) continue;
    byTime.set(time, { time, value: Number(bar.close) });
  }
  return Array.from(byTime.values()).sort((a, b) => Number(a.time) - Number(b.time));
}

export function barsToCandlestickData(bars: TradeChartBar[]): CandlestickData<Time>[] {
  const byTime = new Map<number, CandlestickData<Time>>();
  for (const bar of bars) {
    const time = toChartUnixTime(bar.time);
    if (time == null) continue;
    byTime.set(time, {
      time,
      open: Number(bar.open),
      high: Number(bar.high),
      low: Number(bar.low),
      close: Number(bar.close),
    });
  }
  return Array.from(byTime.values()).sort((a, b) => Number(a.time) - Number(b.time));
}

export function buildSeriesMarkers(bars: TradeChartBar[], markers: TradeChartMarker[]): SeriesMarker<Time>[] {
  const byPositionIndex = new Map<number, number>();
  let nextPairIndex = 1;

  const byTimeThenPosition = (a: TradeChartMarker, b: TradeChartMarker) => {
    const ams = new Date(a.time).getTime();
    const bms = new Date(b.time).getTime();
    const at = Number.isFinite(ams) ? ams : 0;
    const bt = Number.isFinite(bms) ? bms : 0;
    if (at !== bt) return at - bt;
    return a.position_id - b.position_id;
  };

  // Pair numbering is anchored on entries, so a trade reads as B1 -> S1, B2 -> S2, ...
  for (const m of [...markers].filter((x) => x.kind === "buy").sort(byTimeThenPosition)) {
    if (byPositionIndex.has(m.position_id)) continue;
    byPositionIndex.set(m.position_id, nextPairIndex++);
  }
  // Fallback: if a chart slice contains only exit markers for some position_ids.
  for (const m of [...markers].sort(byTimeThenPosition)) {
    if (byPositionIndex.has(m.position_id)) continue;
    byPositionIndex.set(m.position_id, nextPairIndex++);
  }

  const placed = markers
    .map((m) => {
      const barTime = nearestBarTime(bars, m.time);
      const markerMs = new Date(m.time).getTime();
      return {
        marker: m,
        barTime,
        markerMs: Number.isFinite(markerMs) ? markerMs : 0,
      };
    })
    .filter((x): x is { marker: TradeChartMarker; barTime: Time; markerMs: number } => x.barTime != null)
    .sort((a, b) => {
      if (a.markerMs !== b.markerMs) return a.markerMs - b.markerMs;
      // When two events land at the same timestamp, show exits first then entries.
      if (a.marker.kind !== b.marker.kind) return a.marker.kind === "sell" ? -1 : 1;
      return a.marker.position_id - b.marker.position_id;
    });

  const out: SeriesMarker<Time>[] = [];
  const perBarSlots = new Map<string, { buy: number; sell: number }>();

  for (const item of placed) {
    const m = item.marker;
    const isBuy = m.kind === "buy";
    const pairIndex = byPositionIndex.get(m.position_id) ?? 0;
    const barKey = String(item.barTime);
    const slots = perBarSlots.get(barKey) ?? { buy: 0, sell: 0 };
    const sideIndex = isBuy ? slots.buy : slots.sell;
    if (isBuy) slots.buy += 1;
    else slots.sell += 1;
    perBarSlots.set(barKey, slots);

    const stacked = sideIndex > 0;
    out.push({
      time: item.barTime,
      position: stacked ? "inBar" : isBuy ? "belowBar" : "aboveBar",
      color: isBuy ? "#16a34a" : "#dc2626",
      shape: stacked ? (isBuy ? "circle" : "square") : isBuy ? "arrowUp" : "arrowDown",
      // Keep entry/exit labels paired by trade id: B1/S1, B2/S2, ...
      text: `${isBuy ? "B" : "S"}${pairIndex || "?"}`,
    });
  }

  return out;
}
