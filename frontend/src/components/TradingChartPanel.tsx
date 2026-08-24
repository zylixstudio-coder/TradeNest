import { useCallback, useEffect, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  isUTCTimestamp,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type LogicalRange,
  type Time,
} from "lightweight-charts";
import { CandlestickChart, LineChart } from "lucide-react";

import { api } from "../api/client";
import type { TradeChartResponse } from "../types";
import {
  barsToCandlestickData,
  barsToLineData,
  buildSeriesMarkers,
  formatNiftyPrice,
  lwTimeToIstLabel,
} from "../utils/tradeChart";
import {
  readChartSeriesKind,
  readChartVisibleRange,
  writeChartSeriesKind,
  writeChartVisibleRange,
} from "../utils/uiPreferences";
import { ChartToolbarDropdown } from "./ChartToolbarDropdown";

type ChartSymbol = "NIFTY" | "SENSEX" | "GOLD" | "GOLD MINI";

type Props = {
  sessionDate: string;
  onSessionDateChange: (date: string) => void;
  /** Symbols the backend tracks (from /health). Defaults to NIFTY + SENSEX + GOLD + GOLD MINI. */
  availableSymbols?: string[];
};

const CHART_TIMEFRAMES = ["1m", "5m", "10m", "15m", "30m", "1h", "2h", "4h", "1d"] as const;
type ChartTimeframe = (typeof CHART_TIMEFRAMES)[number];
type ChartSeriesKind = "candles" | "line";

const CHART_SYMBOL_LABELS: Record<ChartSymbol, string> = {
  NIFTY: "NIFTY (Nifty 50)",
  SENSEX: "SENSEX (BSE Sensex)",
  GOLD: "GOLD (MCX Gold)",
  "GOLD MINI": "GOLD MINI (MCX Gold Mini)",
};

const DEFAULT_CHART_SYMBOLS: ChartSymbol[] = ["NIFTY", "SENSEX", "GOLD", "GOLD MINI"];

const CHART_LIMITS: Record<ChartTimeframe, number> = {
  "1m": 500,
  "5m": 500,
  "10m": 220,
  "15m": 220,
  "30m": 200,
  "1h": 200,
  "2h": 160,
  "4h": 120,
  "1d": 300,
};

const PRICE_SCALE_OPTS = {
  borderColor: "#253041",
  minimumWidth: 132,
  entireTextOnly: false,
} as const;

const TIMEFRAME_GROUPS = [
  {
    title: "MINUTES",
    options: [
      { value: "1m" as const, label: "1 minute" },
      { value: "5m" as const, label: "5 minutes" },
      { value: "10m" as const, label: "10 minutes" },
      { value: "15m" as const, label: "15 minutes" },
      { value: "30m" as const, label: "30 minutes" },
    ],
  },
  {
    title: "HOURS",
    options: [
      { value: "1h" as const, label: "1 hour" },
      { value: "2h" as const, label: "2 hours" },
      { value: "4h" as const, label: "4 hours" },
    ],
  },
  {
    title: "DAYS",
    options: [{ value: "1d" as const, label: "1 day" }],
  },
];

const CHART_TYPE_GROUPS = [
  {
    title: "CHART TYPE",
    options: [
      {
        value: "candles" as const,
        label: "Candles",
        icon: <CandlestickChart size={16} strokeWidth={2} />,
      },
      {
        value: "line" as const,
        label: "Line",
        icon: <LineChart size={16} strokeWidth={2} />,
      },
    ],
  },
];

function timeframeLabel(tf: ChartTimeframe): string {
  const labels: Record<ChartTimeframe, string> = {
    "1m": "1m",
    "5m": "5m",
    "10m": "10m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "2h": "2h",
    "4h": "4h",
    "1d": "1D",
  };
  return labels[tf];
}

function timeframeTitle(tf: ChartTimeframe): string {
  const titles: Record<ChartTimeframe, string> = {
    "1m": "1 minute",
    "5m": "5 minutes",
    "10m": "10 minutes",
    "15m": "15 minutes",
    "30m": "30 minutes",
    "1h": "1 hour",
    "2h": "2 hours",
    "4h": "4 hours",
    "1d": "1 day",
  };
  return titles[tf];
}

function isChartTimeframe(value: string): value is ChartTimeframe {
  return (CHART_TIMEFRAMES as readonly string[]).includes(value);
}

function chartVisibleRangeKey(
  symbol: ChartSymbol,
  sessionDate: string,
  timeframe: ChartTimeframe,
  seriesKind: ChartSeriesKind,
): string {
  return `${symbol}|${sessionDate}|${timeframe}|${seriesKind}`;
}
const TIMEFRAME_STORAGE_KEY = "trading-chart-timeframe";
const SYMBOL_STORAGE_KEY = "trading-chart-symbol";

function isChartSymbol(value: string): value is ChartSymbol {
  return value === "NIFTY" || value === "SENSEX" || value === "GOLD" || value === "GOLD MINI";
}

function normalizeChartSymbols(raw: string[] | undefined): ChartSymbol[] {
  const out: ChartSymbol[] = [];
  // Always offer the supported chart instruments, then keep any backend-provided extras.
  for (const s of [...DEFAULT_CHART_SYMBOLS, ...(raw ?? [])]) {
    const u = s.trim().toUpperCase();
    if (isChartSymbol(u) && !out.includes(u)) out.push(u);
  }
  return out.length ? out : DEFAULT_CHART_SYMBOLS;
}

function loadStoredChartSymbol(fallback: ChartSymbol): ChartSymbol {
  try {
    const saved = localStorage.getItem(SYMBOL_STORAGE_KEY);
    if (saved && isChartSymbol(saved)) return saved;
  } catch {
    /* private mode / blocked storage */
  }
  return fallback;
}

function buildSymbolGroups(symbols: ChartSymbol[]) {
  return [
    {
      title: "INSTRUMENT",
      options: symbols.map((value) => ({
        value,
        label: CHART_SYMBOL_LABELS[value] ?? value,
      })),
    },
  ];
}
const CHART_POLL_MS: Record<ChartTimeframe, number> = {
  "1m": 3_000,
  "5m": 5_000,
  "10m": 5_000,
  "15m": 10_000,
  "30m": 15_000,
  "1h": 30_000,
  "2h": 45_000,
  "4h": 60_000,
  "1d": 60_000,
};

function loadStoredTimeframe(): ChartTimeframe {
  try {
    const saved = localStorage.getItem(TIMEFRAME_STORAGE_KEY);
    if (saved && isChartTimeframe(saved)) return saved;
  } catch {
    /* private mode / blocked storage */
  }
  return "5m";
}

function mergeBars(existing: TradeChartResponse["bars"], incoming: TradeChartResponse["bars"]) {
  const byTime = new Map<string, TradeChartResponse["bars"][number]>();
  for (const row of existing) byTime.set(row.time, row);
  for (const row of incoming) byTime.set(row.time, row);
  return Array.from(byTime.values()).sort((a, b) => a.time.localeCompare(b.time));
}

function mergeMarkers(existing: TradeChartResponse["markers"], incoming: TradeChartResponse["markers"]) {
  const byKey = new Map<string, TradeChartResponse["markers"][number]>();
  for (const row of existing) {
    byKey.set(`${row.position_id}|${row.kind}|${row.time}`, row);
  }
  for (const row of incoming) {
    byKey.set(`${row.position_id}|${row.kind}|${row.time}`, row);
  }
  return Array.from(byKey.values()).sort((a, b) => {
    const ta = new Date(a.time).getTime();
    const tb = new Date(b.time).getTime();
    if (ta !== tb) return ta - tb;
    return a.position_id - b.position_id;
  });
}

function mergeChartPayload(existing: TradeChartResponse | null, incoming: TradeChartResponse): TradeChartResponse {
  if (!existing) return incoming;
  const bars = mergeBars(existing.bars, incoming.bars);
  const markers = mergeMarkers(existing.markers, incoming.markers);
  return {
    ...incoming,
    bars,
    markers,
    bar_count: bars.length,
    marker_count: markers.length,
    last_close: bars.length ? Number(bars[bars.length - 1].close) : incoming.last_close,
  };
}

export function TradingChartPanel({ sessionDate, onSessionDateChange, availableSymbols }: Props) {
  const symbolOptions = normalizeChartSymbols(availableSymbols);
  const defaultSymbol = symbolOptions[0] ?? "NIFTY";
  const [symbol, setSymbol] = useState<ChartSymbol>(() => {
    const stored = loadStoredChartSymbol(defaultSymbol);
    return symbolOptions.includes(stored) ? stored : defaultSymbol;
  });
  const [timeframe, setTimeframe] = useState<ChartTimeframe>(loadStoredTimeframe);
  const [seriesKind, setSeriesKind] = useState<ChartSeriesKind>(() => readChartSeriesKind("candles"));
  const [chart, setChart] = useState<TradeChartResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [lastRefreshAt, setLastRefreshAt] = useState<Date | null>(null);
  const [loadingHistory, setLoadingHistory] = useState(false);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartApiRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick" | "Line", Time> | null>(null);
  const seriesKindRef = useRef<ChartSeriesKind>("candles");
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const priceLinesRef = useRef<IPriceLine[]>([]);
  const fitContextRef = useRef("");
  const lastBarMetaRef = useRef({ count: 0, lastTime: "" });
  const chartSnapshotRef = useRef<TradeChartResponse | null>(null);
  const historyLoadingRef = useRef(false);
  const historyDebounceRef = useRef<number | null>(null);
  const rangeSaveDebounceRef = useRef<number | null>(null);
  const suppressRangeSaveRef = useRef(false);
  const hasMoreHistoryRef = useRef(true);

  const buyCount = chart?.markers.filter((m) => m.kind === "buy").length ?? 0;
  const sellCount = chart?.markers.filter((m) => m.kind === "sell").length ?? 0;
  const hasBars = (chart?.bars.length ?? 0) > 0;

  const fetchChart = useCallback(
    async (beforeTime?: string) => {
      const params = new URLSearchParams({
        symbol,
        timeframe,
        limit: String(CHART_LIMITS[timeframe]),
        session_date: sessionDate,
      });
      if (beforeTime) params.set("before_time", beforeTime);
      const res = await api.get<TradeChartResponse>(`/trading/chart?${params.toString()}`);
      return res.data;
    },
    [sessionDate, symbol, timeframe],
  );

  const refreshChart = useCallback(async (opts?: { background?: boolean }) => {
    const background = Boolean(opts?.background);
    if (!background) setLoading(true);
    else setRefreshing(true);
    try {
      const data = await fetchChart();
      hasMoreHistoryRef.current = Boolean(data.has_more_history);
      setChart((prev) => {
        const merged = mergeChartPayload(prev, data);
        chartSnapshotRef.current = merged;
        return merged;
      });
      setLastRefreshAt(new Date());
    } catch {
      /* keep last */
    } finally {
      if (!background) setLoading(false);
      else setRefreshing(false);
    }
  }, [fetchChart]);

  const loadOlderHistory = useCallback(async () => {
    if (historyLoadingRef.current || !hasMoreHistoryRef.current) return;
    const before = chartSnapshotRef.current?.bars[0]?.time;
    if (!before) return;
    historyLoadingRef.current = true;
    setLoadingHistory(true);
    try {
      const data = await fetchChart(before);
      hasMoreHistoryRef.current = Boolean(data.has_more_history);
      setChart((prev) => {
        const merged = mergeChartPayload(prev, data);
        chartSnapshotRef.current = merged;
        return merged;
      });
    } catch {
      /* ignore and keep current chart */
    } finally {
      historyLoadingRef.current = false;
      setLoadingHistory(false);
    }
  }, [fetchChart]);

  useEffect(() => {
    if (!symbolOptions.includes(symbol)) {
      setSymbol(symbolOptions[0] ?? "NIFTY");
    }
  }, [symbol, symbolOptions]);

  useEffect(() => {
    setChart(null);
    chartSnapshotRef.current = null;
    hasMoreHistoryRef.current = true;
    historyLoadingRef.current = false;
    setLoadingHistory(false);
    fitContextRef.current = "";
    lastBarMetaRef.current = { count: 0, lastTime: "" };
  }, [sessionDate, symbol, timeframe]);

  useEffect(() => {
    void refreshChart();
    const pollMs = CHART_POLL_MS[timeframe];
    const timer = setInterval(() => void refreshChart({ background: true }), pollMs);
    return () => clearInterval(timer);
  }, [refreshChart, timeframe]);

  useEffect(() => {
    chartSnapshotRef.current = chart;
  }, [chart]);

  const attachSeries = useCallback(
    (lwChart: IChartApi, kind: ChartSeriesKind) => {
      if (seriesRef.current) {
        if (markersRef.current) {
          markersRef.current.detach();
          markersRef.current = null;
        }
        for (const line of priceLinesRef.current) {
          seriesRef.current.removePriceLine(line);
        }
        priceLinesRef.current = [];
        lwChart.removeSeries(seriesRef.current);
        seriesRef.current = null;
      }

      const series =
        kind === "candles"
          ? lwChart.addSeries(CandlestickSeries, {
              upColor: "#26a69a",
              downColor: "#ef5350",
              borderVisible: false,
              wickUpColor: "#26a69a",
              wickDownColor: "#ef5350",
              priceFormat: {
                type: "custom",
                minMove: 0.01,
                formatter: formatNiftyPrice,
                tickmarksFormatter: (prices: number[]) => prices.map(formatNiftyPrice),
              },
            })
          : lwChart.addSeries(LineSeries, {
              color: "#2962ff",
              lineWidth: 2,
              crosshairMarkerVisible: true,
              priceFormat: {
                type: "custom",
                minMove: 0.01,
                formatter: formatNiftyPrice,
                tickmarksFormatter: (prices: number[]) => prices.map(formatNiftyPrice),
              },
            });

      seriesRef.current = series;
      seriesKindRef.current = kind;
      markersRef.current = createSeriesMarkers(series, []);
      return series;
    },
    [],
  );

  useEffect(() => {
    const el = containerRef.current;
    if (!el || chartApiRef.current) return;

      const lwChart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#070b12" },
        textColor: "#94a3b8",
        fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif",
      },
      grid: {
        vertLines: { color: "rgba(148, 163, 184, 0.09)" },
        horzLines: { color: "rgba(148, 163, 184, 0.09)" },
      },
      crosshair: { mode: CrosshairMode.MagnetOHLC },
      localization: {
        locale: "en-IN",
        timeFormatter: (time: Time) => lwTimeToIstLabel(time, { showDate: true }) || "",
        priceFormatter: formatNiftyPrice,
        tickmarksPriceFormatter: (prices: number[]) => prices.map(formatNiftyPrice),
      },
      rightPriceScale: PRICE_SCALE_OPTS,
      timeScale: {
        borderColor: "#253041",
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: (time: Time) => {
          if (!isUTCTimestamp(time)) return null;
          return lwTimeToIstLabel(time) || null;
        },
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
    });

    attachSeries(lwChart, "candles");
    chartApiRef.current = lwChart;

    const resize = () => {
      if (!containerRef.current) return;
      lwChart.applyOptions({
        width: containerRef.current.clientWidth,
        height: containerRef.current.clientHeight,
        rightPriceScale: PRICE_SCALE_OPTS,
      });
    };

    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(el);

    return () => {
      observer.disconnect();
      markersRef.current = null;
      seriesRef.current = null;
      chartApiRef.current = null;
      priceLinesRef.current = [];
      lwChart.remove();
    };
  }, [attachSeries]);

  useEffect(() => {
    const lwChart = chartApiRef.current;
    if (!lwChart) return;
    if (seriesKindRef.current !== seriesKind) {
      attachSeries(lwChart, seriesKind);
    }
  }, [attachSeries, seriesKind]);

  useEffect(() => {
    const lwChart = chartApiRef.current;
    if (!lwChart) return;
    const contextKey = chartVisibleRangeKey(symbol, sessionDate, timeframe, seriesKind);
    const onRangeChange = (range: LogicalRange | null) => {
      if (!range) return;

      if (!suppressRangeSaveRef.current) {
        if (rangeSaveDebounceRef.current != null) window.clearTimeout(rangeSaveDebounceRef.current);
        rangeSaveDebounceRef.current = window.setTimeout(() => {
          writeChartVisibleRange({
            contextKey,
            from: range.from,
            to: range.to,
          });
        }, 200);
      }

      if (range.from > 8) return;
      if (historyDebounceRef.current != null) return;
      historyDebounceRef.current = window.setTimeout(() => {
        historyDebounceRef.current = null;
        void loadOlderHistory();
      }, 250);
    };
    lwChart.timeScale().subscribeVisibleLogicalRangeChange(onRangeChange);
    return () => {
      lwChart.timeScale().unsubscribeVisibleLogicalRangeChange(onRangeChange);
      if (historyDebounceRef.current != null) {
        window.clearTimeout(historyDebounceRef.current);
        historyDebounceRef.current = null;
      }
      if (rangeSaveDebounceRef.current != null) {
        window.clearTimeout(rangeSaveDebounceRef.current);
        rangeSaveDebounceRef.current = null;
      }
    };
  }, [chart?.bar_count, loadOlderHistory, seriesKind, sessionDate, symbol, timeframe]);

  useEffect(() => {
    const series = seriesRef.current;
    const lwChart = chartApiRef.current;
    const markersApi = markersRef.current;
    if (!series || !lwChart || !markersApi || !chart?.bars.length) return;

    if (seriesKind === "candles") {
      (series as ISeriesApi<"Candlestick", Time>).setData(barsToCandlestickData(chart.bars));
    } else {
      (series as ISeriesApi<"Line", Time>).setData(barsToLineData(chart.bars));
    }
    markersApi.setMarkers(buildSeriesMarkers(chart.bars, chart.markers));

    for (const line of priceLinesRef.current) {
      series.removePriceLine(line);
    }
    priceLinesRef.current = [];

    for (const m of chart.markers) {
      const isBuy = m.kind === "buy";
      const line = series.createPriceLine({
        price: m.price,
        color: isBuy ? "#16a34a" : "#dc2626",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: isBuy ? `Entry ${formatNiftyPrice(m.price)}` : `Exit ${formatNiftyPrice(m.price)}`,
      });
      priceLinesRef.current.push(line);
    }

    const el = containerRef.current;
    if (el) {
      lwChart.applyOptions({
        width: el.clientWidth,
        height: el.clientHeight,
        rightPriceScale: PRICE_SCALE_OPTS,
      });
    }

    const fitContext = `${sessionDate}|${timeframe}|${seriesKind}`;
    const rangeContextKey = chartVisibleRangeKey(symbol, sessionDate, timeframe, seriesKind);
    const barCount = chart.bars.length;
    const lastBarTime = chart.bars[barCount - 1]?.time ?? "";

    if (fitContext !== fitContextRef.current) {
      const savedRange = readChartVisibleRange(rangeContextKey);
      suppressRangeSaveRef.current = true;
      if (savedRange) {
        lwChart.timeScale().setVisibleLogicalRange({ from: savedRange.from, to: savedRange.to });
      } else {
        lwChart.timeScale().fitContent();
      }
      window.setTimeout(() => {
        suppressRangeSaveRef.current = false;
      }, 0);
      fitContextRef.current = fitContext;
    } else if (
      barCount > lastBarMetaRef.current.count ||
      (lastBarTime && lastBarTime !== lastBarMetaRef.current.lastTime)
    ) {
      suppressRangeSaveRef.current = true;
      try {
        lwChart.timeScale().scrollToRealTime();
      } catch {
        /* chart not ready */
      }
      window.setTimeout(() => {
        suppressRangeSaveRef.current = false;
      }, 0);
    }
    lastBarMetaRef.current = { count: barCount, lastTime: lastBarTime };
  }, [chart?.bars, chart?.markers, chart?.session_date, seriesKind, sessionDate, symbol, timeframe]);

  return (
    <section className="panel panel--trading-chart">
      <div className="trading-chart-toolbar">
        <div className="trading-chart-toolbar-left">
          <ChartToolbarDropdown
            label={CHART_SYMBOL_LABELS[symbol] ?? symbol}
            value={symbol}
            groups={buildSymbolGroups(symbolOptions)}
            onChange={(v) => {
              if (!isChartSymbol(v)) return;
              setSymbol(v);
              try {
                localStorage.setItem(SYMBOL_STORAGE_KEY, v);
              } catch {
                /* ignore */
              }
            }}
            menuClassName="chart-toolbar-menu--compact"
          />
          <ChartToolbarDropdown
            label={timeframeTitle(timeframe)}
            value={timeframe}
            groups={TIMEFRAME_GROUPS}
            onChange={(v) => {
              if (!isChartTimeframe(v)) return;
              setTimeframe(v);
              try {
                localStorage.setItem(TIMEFRAME_STORAGE_KEY, v);
              } catch {
                /* ignore */
              }
            }}
          />
          <ChartToolbarDropdown
            label={seriesKind === "candles" ? "Candles" : "Line"}
            value={seriesKind}
            groups={CHART_TYPE_GROUPS}
            onChange={(v) => {
              if (v !== "candles" && v !== "line") return;
              setSeriesKind(v);
              writeChartSeriesKind(v);
            }}
            icon={
              seriesKind === "candles" ? (
                <CandlestickChart size={16} strokeWidth={2} />
              ) : (
                <LineChart size={16} strokeWidth={2} />
              )
            }
            menuClassName="chart-toolbar-menu--compact"
          />
        </div>
        <div className="trading-chart-toolbar-right">
          <label className="trade-chart-date-label">
            Session
            <input
              type="date"
              value={sessionDate}
              onChange={(e) => onSessionDateChange(e.target.value)}
            />
          </label>
          <div className="trade-chart-badges">
            <span className="panel-badge">{chart?.bar_count ?? 0} bars</span>
            <span className="panel-badge trade-badge-buy">{buyCount} entries</span>
            <span className="panel-badge trade-badge-sell">{sellCount} exits</span>
            {loadingHistory ? <span className="panel-badge">Loading older candles…</span> : null}
            <span className="panel-badge panel-badge--live" title="Chart auto-refreshes from database candles">
              {refreshing ? "Updating…" : "Live"}
            </span>
            {lastRefreshAt ? (
              <span className="panel-badge" title="Last successful chart fetch">
                Synced {lastRefreshAt.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
              </span>
            ) : null}
            {chart?.last_close != null ? (
              <span className="panel-badge panel-badge--dark">
                Last {formatNiftyPrice(Number(chart.last_close))}
              </span>
            ) : null}
          </div>
        </div>
      </div>

      <div className="trading-chart-meta">
        <div>
          <h3>
            {symbol} · {timeframeLabel(timeframe)} · {seriesKind === "candles" ? "candles" : "line"}
          </h3>
          <p className="subtext trade-chart-hint">
            {seriesKind === "candles"
              ? `${timeframeTitle(timeframe)} chart with paired BUY/SELL markers (B1 with S1, B2 with S2). Auto-updates every few seconds when the bot syncs candles. Pan left for older history. Times in IST.`
              : `${timeframeTitle(timeframe)} close line with entry/exit markers.`}
          </p>
        </div>
        <div className="trade-chart-legend">
          {seriesKind === "candles" ? (
            <>
              <span>
                <span className="legend-candle legend-candle-up" /> Up candle
              </span>
              <span>
                <span className="legend-candle legend-candle-down" /> Down candle
              </span>
            </>
          ) : (
            <span>
              <span className="legend-line" /> Close price
            </span>
          )}
          <span>
            <span className="legend-dot legend-dot-buy" /> Entry (BUY)
          </span>
          <span>
            <span className="legend-dot legend-dot-sell" /> Exit (SELL)
          </span>
        </div>
      </div>

      <div className="trade-chart-wrap trade-chart-wrap--candles trading-chart-canvas">
        {!hasBars ? (
          <p className="subtext trade-chart-empty trade-chart-empty--overlay">
            {loading
              ? "Loading chart…"
              : `No ${timeframe} candles for this date. Run the bot during market hours or pick another day.`}
          </p>
        ) : null}
        <div ref={containerRef} className="trade-chart-lw" />
      </div>
    </section>
  );
}
