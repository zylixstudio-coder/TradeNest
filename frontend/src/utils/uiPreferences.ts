/** Browser persistence for dashboard filters and chart UI state. */

export const UI_STORAGE_KEYS = {
  tradeLogFilters: "trading-log-filters",
  tradeLogScrollTop: "trading-log-scroll-top",
  chartSessionDate: "trading-chart-session-date",
  chartSeriesKind: "trading-chart-series-kind",
  chartVisibleRange: "trading-chart-visible-range",
  kiteConnectPanelOpen: "kite-connect-panel-open",
  upstoxConnectPanelOpen: "upstox-connect-panel-open",
} as const;

export type TradeLogFiltersState = {
  symbol: string;
  date: string;
  side: string;
  action: string;
};

export type ChartVisibleRangeState = {
  contextKey: string;
  from: number;
  to: number;
};

function readRaw(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeRaw(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode / quota */
  }
}

function removeRaw(key: string): void {
  try {
    localStorage.removeItem(key);
  } catch {
    /* ignore */
  }
}

export function readJsonStorage<T>(key: string, validate: (value: unknown) => value is T): T | null {
  const raw = readRaw(key);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return validate(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function writeJsonStorage(key: string, value: unknown): void {
  writeRaw(key, JSON.stringify(value));
}

export function readTradeLogFilters(): TradeLogFiltersState | null {
  return readJsonStorage(UI_STORAGE_KEYS.tradeLogFilters, isTradeLogFiltersState);
}

export function writeTradeLogFilters(filters: TradeLogFiltersState): void {
  writeJsonStorage(UI_STORAGE_KEYS.tradeLogFilters, filters);
}

export function clearTradeLogFilters(): void {
  removeRaw(UI_STORAGE_KEYS.tradeLogFilters);
  removeRaw(UI_STORAGE_KEYS.tradeLogScrollTop);
}

export function readTradeLogScrollTop(): number {
  const raw = readRaw(UI_STORAGE_KEYS.tradeLogScrollTop);
  if (!raw) return 0;
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

export function writeTradeLogScrollTop(scrollTop: number): void {
  if (!Number.isFinite(scrollTop) || scrollTop < 0) return;
  writeRaw(UI_STORAGE_KEYS.tradeLogScrollTop, String(Math.round(scrollTop)));
}

function isTradeLogFiltersState(value: unknown): value is TradeLogFiltersState {
  if (!value || typeof value !== "object") return false;
  const row = value as Record<string, unknown>;
  return (
    typeof row.symbol === "string" &&
    typeof row.date === "string" &&
    typeof row.side === "string" &&
    typeof row.action === "string"
  );
}

export function readChartSessionDate(fallback: string): string {
  const saved = readRaw(UI_STORAGE_KEYS.chartSessionDate);
  if (saved && /^\d{4}-\d{2}-\d{2}$/.test(saved)) return saved;
  return fallback;
}

export function writeChartSessionDate(date: string): void {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return;
  writeRaw(UI_STORAGE_KEYS.chartSessionDate, date);
}

export type ChartSeriesKind = "candles" | "line";

export function readChartSeriesKind(fallback: ChartSeriesKind): ChartSeriesKind {
  const saved = readRaw(UI_STORAGE_KEYS.chartSeriesKind);
  return saved === "line" || saved === "candles" ? saved : fallback;
}

export function writeChartSeriesKind(kind: ChartSeriesKind): void {
  writeRaw(UI_STORAGE_KEYS.chartSeriesKind, kind);
}

export function readChartVisibleRange(contextKey: string): ChartVisibleRangeState | null {
  const saved = readJsonStorage(UI_STORAGE_KEYS.chartVisibleRange, isChartVisibleRangeState);
  if (!saved || saved.contextKey !== contextKey) return null;
  if (!Number.isFinite(saved.from) || !Number.isFinite(saved.to) || saved.to <= saved.from) return null;
  return saved;
}

export function writeChartVisibleRange(range: ChartVisibleRangeState): void {
  writeJsonStorage(UI_STORAGE_KEYS.chartVisibleRange, range);
}

function isChartVisibleRangeState(value: unknown): value is ChartVisibleRangeState {
  if (!value || typeof value !== "object") return false;
  const row = value as Record<string, unknown>;
  return (
    typeof row.contextKey === "string" &&
    typeof row.from === "number" &&
    typeof row.to === "number"
  );
}

export function readKiteConnectPanelOpen(defaultOpen = true): boolean {
  const saved = readRaw(UI_STORAGE_KEYS.kiteConnectPanelOpen);
  if (saved === "0" || saved === "false") return false;
  if (saved === "1" || saved === "true") return true;
  return defaultOpen;
}

export function writeKiteConnectPanelOpen(open: boolean): void {
  writeRaw(UI_STORAGE_KEYS.kiteConnectPanelOpen, open ? "1" : "0");
}

export function readUpstoxConnectPanelOpen(defaultOpen = true): boolean {
  const saved = readRaw(UI_STORAGE_KEYS.upstoxConnectPanelOpen);
  if (saved === "0" || saved === "false") return false;
  if (saved === "1" || saved === "true") return true;
  return defaultOpen;
}

export function writeUpstoxConnectPanelOpen(open: boolean): void {
  writeRaw(UI_STORAGE_KEYS.upstoxConnectPanelOpen, open ? "1" : "0");
}
