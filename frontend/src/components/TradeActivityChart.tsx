import { useCallback, useEffect, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  isUTCTimestamp,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type Time,
} from "lightweight-charts";

import { api } from "../api/client";
import type { TradeChartResponse } from "../types";
import {
  barsToCandlestickData,
  buildSeriesMarkers,
  formatNiftyPrice,
  lwTimeToIstLabel,
} from "../utils/tradeChart";
import { TradeCandlesTable } from "./TradeCandlesTable";

type Props = {
  chart: TradeChartResponse | null;
  loading?: boolean;
  sessionDate: string;
  onSessionDateChange: (date: string) => void;
};

type ViewMode = "chart" | "table";

const PRICE_SCALE_OPTS = {
  borderColor: "#e2e8f0",
  minimumWidth: 132,
  entireTextOnly: false,
} as const;

export function TradeActivityChart({
  chart,
  loading,
  sessionDate,
  onSessionDateChange,
}: Props) {
  const [view, setView] = useState<ViewMode>("chart");
  const [minuteChart, setMinuteChart] = useState<TradeChartResponse | null>(null);
  const [minuteLoading, setMinuteLoading] = useState(false);
  const activeSymbol = chart?.symbol ?? minuteChart?.symbol ?? "NIFTY";

  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartApiRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick", Time> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const priceLinesRef = useRef<IPriceLine[]>([]);
  const fitContextRef = useRef("");

  const active = view === "chart" ? chart : minuteChart;
  const buyCount = active?.markers.filter((m) => m.kind === "buy").length ?? 0;
  const sellCount = active?.markers.filter((m) => m.kind === "sell").length ?? 0;
  const hasBars = (view === "chart" ? chart?.bars.length : minuteChart?.bars.length) ?? 0;

  const refreshMinute = useCallback(async () => {
    setMinuteLoading(true);
    try {
      const res = await api.get<TradeChartResponse>(
        `/trading/chart?symbol=${encodeURIComponent(activeSymbol)}&timeframe=1m&limit=500&session_date=${encodeURIComponent(sessionDate)}`,
      );
      setMinuteChart(res.data);
    } catch {
      /* keep last */
    } finally {
      setMinuteLoading(false);
    }
  }, [activeSymbol, sessionDate]);

  useEffect(() => {
    if (view === "table") void refreshMinute();
  }, [view, refreshMinute]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || chartApiRef.current) return;

    const lwChart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#ffffff" },
        textColor: "#475569",
        fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif",
      },
      grid: {
        vertLines: { color: "#f1f5f9" },
        horzLines: { color: "#f1f5f9" },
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
        borderColor: "#e2e8f0",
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

    const series = lwChart.addSeries(CandlestickSeries, {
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
    });

    chartApiRef.current = lwChart;
    seriesRef.current = series;
    markersRef.current = createSeriesMarkers(series, []);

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
  }, []);

  useEffect(() => {
    const series = seriesRef.current;
    const lwChart = chartApiRef.current;
    const markersApi = markersRef.current;
    if (!series || !lwChart || !markersApi || view !== "chart" || !chart?.bars.length) return;

    series.setData(barsToCandlestickData(chart.bars));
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

    const fitContext = `${chart?.session_date ?? sessionDate}|${view}`;
    if (fitContext !== fitContextRef.current) {
      lwChart.timeScale().fitContent();
      fitContextRef.current = fitContext;
    }
  }, [chart?.bars, chart?.markers, chart?.session_date, view, sessionDate]);

  const lastClose = view === "chart" ? chart?.last_close : minuteChart?.last_close;
  const barCount = view === "chart" ? chart?.bar_count : minuteChart?.bar_count;

  return (
    <section className="panel panel--trade-chart">
      <div className="panel-head">
        <div>
          <h3>{activeSymbol} · {view === "chart" ? "5m candlestick" : "1m candles (table)"}</h3>
          <p className="subtext trade-chart-hint">
            {view === "chart" ? (
              <>
                5-minute chart with paired BUY/SELL markers (B1 with S1, B2 with S2). Times in <strong>IST</strong>. Use{" "}
                <strong>1m table</strong> for minute-by-minute OHLC.
              </>
            ) : (
              <>
                One row per minute (09:15–15:30 IST). Synced from Kite. Regime tiering uses the selected base ATR
                source (5m or 10m); signals still use 5m ATR.
              </>
            )}
          </p>
        </div>
        <div className="trade-chart-controls">
          <div className="trade-chart-view-tabs">
            <button
              type="button"
              className={view === "chart" ? "view-tab view-tab--active" : "view-tab"}
              onClick={() => setView("chart")}
            >
              5m chart
            </button>
            <button
              type="button"
              className={view === "table" ? "view-tab view-tab--active" : "view-tab"}
              onClick={() => setView("table")}
            >
              1m table
            </button>
          </div>
          <label className="trade-chart-date-label">
            Session date
            <input
              type="date"
              value={sessionDate}
              onChange={(e) => onSessionDateChange(e.target.value)}
            />
          </label>
          <div className="trade-chart-badges">
            <span className="panel-badge">{barCount ?? 0} bars</span>
            <span className="panel-badge trade-badge-buy">{buyCount} entries</span>
            <span className="panel-badge trade-badge-sell">{sellCount} exits</span>
            {lastClose != null ? (
              <span className="panel-badge">Last {formatNiftyPrice(Number(lastClose))}</span>
            ) : null}
          </div>
        </div>
      </div>

      {view === "chart" ? (
        <>
          <div className="trade-chart-legend">
            <span>
              <span className="legend-candle legend-candle-up" /> Up candle
            </span>
            <span>
              <span className="legend-candle legend-candle-down" /> Down candle
            </span>
            <span>
              <span className="legend-dot legend-dot-buy" /> Entry (BUY)
            </span>
            <span>
              <span className="legend-dot legend-dot-sell" /> Exit (SELL)
            </span>
          </div>
          <div className="trade-chart-wrap trade-chart-wrap--candles">
            {!hasBars ? (
              <p className="subtext trade-chart-empty trade-chart-empty--overlay">
                {loading
                  ? "Loading chart…"
                  : "No 5m candles for this date. Run the bot during market hours or pick another day."}
              </p>
            ) : null}
            <div ref={containerRef} className="trade-chart-lw" />
          </div>
        </>
      ) : (
        <TradeCandlesTable
          bars={minuteChart?.bars ?? []}
          markers={minuteChart?.markers ?? []}
          loading={minuteLoading}
        />
      )}
    </section>
  );
}
