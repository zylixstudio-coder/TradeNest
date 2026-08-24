import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api } from "../api/client";
import { readChartSessionDate, writeChartSessionDate } from "../utils/uiPreferences";
import type {
  BrokerProvider,
  HealthResponse,
  InstrumentTimeframeSetting,
  InstrumentTimeframeSettingsResponse,
  KiteAuthStatus,
  PositionSnapshot,
  RegimeResponse,
  StatusResponse,
  UpstoxAuthStatus,
  SystemEvent,
  TradeChartResponse,
  TradingActivityRow,
} from "../types";

/** How often tier/regime rows are re-fetched (lightweight). */
const REGIME_POLL_MS = 5_000;
/** Full dashboard refresh (health, positions, events list, etc.). */
const FULL_REFRESH_MS = 30_000;
/** Live system_events tail (also triggers regime refresh on relevant types). */
const LIVE_EVENTS_POLL_MS = 3_000;
/** Session price chart + trade markers. */
const TRADE_CHART_POLL_MS = 5_000;

async function fetchRegimesForSymbols(symbols: string[]): Promise<RegimeResponse[]> {
  if (!symbols.length) return [];
  const regimeResults = await Promise.all(
    symbols.map(async (symbol) => {
      try {
        const response = await api.get<RegimeResponse>(`/regime/latest?symbol=${symbol}`);
        return response.data;
      } catch {
        return null;
      }
    }),
  );
  return regimeResults.filter(Boolean) as RegimeResponse[];
}

function eventShouldRefreshRegimes(eventType: string): boolean {
  return (
    eventType.includes("REGIME") ||
    eventType === "TRADE_SIGNAL_EVAL" ||
    eventType === "TRADE_POSITION_OPENED" ||
    eventType === "TRADE_POSITION_CLOSED"
  );
}

function eventShouldRefreshTradeChart(eventType: string): boolean {
  return eventType === "TRADE_POSITION_OPENED" || eventType === "TRADE_POSITION_CLOSED";
}

function eventShouldRefreshTradingActivity(eventType: string): boolean {
  return (
    eventType === "TRADE_OPEN_REQUEST" ||
    eventType === "TRADE_POSITION_OPENED" ||
    eventType === "TRADE_POSITION_CLOSED" ||
    eventType === "TRADE_CLOSE_FAILED" ||
    eventType === "TRADE_SKIP_OPEN" ||
    eventType === "TRADE_OPEN_FAILED" ||
    eventType === "MILESTONE2_POSITION_OPENED" ||
    eventType === "MILESTONE2_POSITION_CLOSED" ||
    eventType === "MILESTONE2_CLOSE_FAILED" ||
    eventType === "MILESTONE2_SKIP_OPEN" ||
    eventType === "MILESTONE2_OPEN_FAILED"
  );
}

export function useBotData() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [regimes, setRegimes] = useState<RegimeResponse[]>([]);
  const [events, setEvents] = useState<SystemEvent[]>([]);
  const [tradingActivity, setTradingActivity] = useState<TradingActivityRow[]>([]);
  const [openPositions, setOpenPositions] = useState<PositionSnapshot[]>([]);
  const [recentClosed, setRecentClosed] = useState<PositionSnapshot[]>([]);
  const [instrumentTimeframeSettings, setInstrumentTimeframeSettings] = useState<InstrumentTimeframeSetting[]>([]);
  const [kiteAuth, setKiteAuth] = useState<KiteAuthStatus | null>(null);
  const [upstoxAuth, setUpstoxAuth] = useState<UpstoxAuthStatus | null>(null);
  const [savingTimeframeSymbol, setSavingTimeframeSymbol] = useState<string | null>(null);
  const [savingBrokerProvider, setSavingBrokerProvider] = useState(false);
  const [savingKiteToken, setSavingKiteToken] = useState(false);
  const [savingUpstoxToken, setSavingUpstoxToken] = useState(false);
  const [tradeChart, setTradeChart] = useState<TradeChartResponse | null>(null);
  const [tradeChartLoading, setTradeChartLoading] = useState(false);
  const [chartSessionDate, setChartSessionDateState] = useState(() =>
    readChartSessionDate(new Date().toISOString().slice(0, 10)),
  );
  const setChartSessionDate = useCallback((date: string) => {
    setChartSessionDateState(date);
    writeChartSessionDate(date);
  }, []);
  const chartSessionDateRef = useRef(chartSessionDate);
  chartSessionDateRef.current = chartSessionDate;
  const [loading, setLoading] = useState(false);
  const [runningCycle, setRunningCycle] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const eventsRef = useRef<SystemEvent[]>([]);
  const healthRef = useRef<HealthResponse | null>(null);
  eventsRef.current = events;
  healthRef.current = health;

  const refreshRegimes = useCallback(async (symbols?: string[]) => {
    const list = symbols ?? healthRef.current?.symbols ?? [];
    if (!list.length) return;
    try {
      const next = await fetchRegimesForSymbols(list);
      setRegimes(next);
    } catch {
      /* ignore; full refresh will surface connection errors */
    }
  }, []);

  const refreshTradeChart = useCallback(async (symbols?: string[], opts?: { background?: boolean }) => {
    const list = symbols ?? healthRef.current?.symbols ?? [];
    const symbol = list[0] ?? "NIFTY";
    if (!opts?.background) setTradeChartLoading(true);
    try {
      const sessionDate = chartSessionDateRef.current;
      const res = await api.get<TradeChartResponse>(
        `/trading/chart?symbol=${encodeURIComponent(symbol)}&timeframe=5m&limit=500&session_date=${encodeURIComponent(sessionDate)}`,
      );
      setTradeChart(res.data);
    } catch {
      /* keep last chart on transient errors */
    } finally {
      if (!opts?.background) setTradeChartLoading(false);
    }
  }, []);

  const refreshTradingActivity = useCallback(async () => {
    try {
      const res = await api.get<TradingActivityRow[]>("/trading/activity?limit=300");
      if (Array.isArray(res.data)) {
        setTradingActivity(res.data);
      }
    } catch {
      /* keep last rows on transient errors */
    }
  }, []);

  const refreshData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [
        healthRes,
        statusRes,
        eventsRes,
        tradeActData,
        openPosData,
        closedData,
        settingsRes,
        kiteAuthRes,
        upstoxAuthRes,
      ] =
        await Promise.all([
        api.get<HealthResponse>("/health"),
        api.get<StatusResponse>("/system/status"),
        api.get<SystemEvent[]>("/system/events?limit=120"),
        api
          .get<TradingActivityRow[]>("/trading/activity?limit=300")
          .then((r) => (Array.isArray(r.data) ? r.data : []))
          .catch(() => [] as TradingActivityRow[]),
        api
          .get<PositionSnapshot[]>("/positions/open")
          .then((r) => r.data)
          .catch(() => [] as PositionSnapshot[]),
        api
          .get<PositionSnapshot[]>("/positions/recent")
          .then((r) => r.data)
          .catch(() => [] as PositionSnapshot[]),
        api
          .get<InstrumentTimeframeSettingsResponse>("/instrument-timeframe-settings")
          .then((r) => r.data)
          .catch(() => ({ symbols: [], settings: [] } as InstrumentTimeframeSettingsResponse)),
        api
          .get<KiteAuthStatus>("/auth/kite/status")
          .then((r) => r.data)
          .catch(() => null as KiteAuthStatus | null),
        api
          .get<UpstoxAuthStatus>("/auth/upstox/status")
          .then((r) => r.data)
          .catch(() => null as UpstoxAuthStatus | null),
      ]);
      const regimeResults = await fetchRegimesForSymbols(healthRes.data.symbols ?? []);
      setHealth(healthRes.data);
      setStatus(statusRes.data);
      setEvents(eventsRes.data);
      setTradingActivity(tradeActData);
      setOpenPositions(openPosData);
      setRecentClosed(closedData);
      setInstrumentTimeframeSettings(settingsRes.settings ?? []);
      setKiteAuth(kiteAuthRes);
      setUpstoxAuth(upstoxAuthRes);
      setRegimes(regimeResults);
      await refreshTradeChart(healthRes.data.symbols ?? []);
    } catch {
      setError("Unable to connect to backend.");
    } finally {
      setLoading(false);
    }
  }, [refreshTradeChart]);

  const mergeLiveEvents = useCallback((incoming: SystemEvent[]) => {
    if (!incoming.length) return;
    setEvents((prev) => {
      const seen = new Set(prev.map((e) => e.id));
      const merged = [...incoming.filter((e) => !seen.has(e.id)), ...prev];
      merged.sort((a, b) => b.id - a.id);
      return merged.slice(0, 200);
    });
  }, []);

  useEffect(() => {
    void refreshData();
    const timer = setInterval(() => void refreshData(), FULL_REFRESH_MS);
    return () => clearInterval(timer);
  }, [refreshData]);

  useEffect(() => {
    const tick = () => void refreshRegimes();
    void tick();
    const timer = setInterval(tick, REGIME_POLL_MS);
    return () => clearInterval(timer);
  }, [refreshRegimes]);

  useEffect(() => {
    void refreshTradeChart();
    const timer = setInterval(
      () => void refreshTradeChart(undefined, { background: true }),
      TRADE_CHART_POLL_MS,
    );
    return () => clearInterval(timer);
  }, [refreshTradeChart, chartSessionDate]);

  useEffect(() => {
    const poll = async () => {
      try {
        const maxId = eventsRef.current.reduce((m, e) => Math.max(m, e.id), 0);
        const res = await api.get<SystemEvent[]>(`/system/events/live?after_id=${maxId}`);
        const incoming = res.data;
        mergeLiveEvents(incoming);
        if (incoming.some((e) => eventShouldRefreshRegimes(e.event_type))) {
          void refreshRegimes();
        }
        if (incoming.some((e) => eventShouldRefreshTradeChart(e.event_type))) {
          void refreshTradeChart(undefined, { background: true });
        }
        if (incoming.some((e) => eventShouldRefreshTradingActivity(e.event_type))) {
          void refreshTradingActivity();
        }
      } catch {
        /* backend may be down; full refresh handles recovery */
      }
    };
    void poll();
    const liveTimer = setInterval(() => void poll(), LIVE_EVENTS_POLL_MS);
    return () => clearInterval(liveTimer);
  }, [mergeLiveEvents, refreshRegimes, refreshTradeChart, refreshTradingActivity]);

  const runCycle = useCallback(async () => {
    setRunningCycle(true);
    try {
      await api.post("/system/run-once");
      await refreshData();
    } finally {
      setRunningCycle(false);
    }
  }, [refreshData]);

  const saveInstrumentTimeframeSetting = useCallback(
    async (symbol: string, setting: InstrumentTimeframeSetting) => {
      setSavingTimeframeSymbol(symbol);
      try {
        await api.put(`/instrument-timeframe-settings/${encodeURIComponent(symbol)}`, setting);
        await refreshData();
        return true;
      } catch {
        setError(`Unable to save timeframe settings for ${symbol}.`);
        return false;
      } finally {
        setSavingTimeframeSymbol(null);
      }
    },
    [refreshData],
  );

  const setBrokerProvider = useCallback(
    async (provider: BrokerProvider) => {
      setSavingBrokerProvider(true);
      try {
        await api.put("/system/broker/provider", { provider });
        await refreshData();
        return true;
      } catch {
        setError("Unable to update broker selection.");
        return false;
      } finally {
        setSavingBrokerProvider(false);
      }
    },
    [refreshData],
  );

  const saveKiteAccessToken = useCallback(
    async (accessToken: string) => {
      setSavingKiteToken(true);
      try {
        await api.put("/auth/kite/token", { access_token: accessToken });
        const statusRes = await api.get<KiteAuthStatus>("/auth/kite/status");
        setKiteAuth(statusRes.data);
        return true;
      } catch {
        setError("Unable to update Kite access token.");
        return false;
      } finally {
        setSavingKiteToken(false);
      }
    },
    [],
  );

  const saveUpstoxAccessToken = useCallback(
    async (accessToken: string) => {
      setSavingUpstoxToken(true);
      try {
        await api.put("/auth/upstox/token", { access_token: accessToken });
        const statusRes = await api.get<UpstoxAuthStatus>("/auth/upstox/status");
        setUpstoxAuth(statusRes.data);
        return true;
      } catch {
        setError("Unable to update Upstox access token.");
        return false;
      } finally {
        setSavingUpstoxToken(false);
      }
    },
    [],
  );

  const startKiteConnect = useCallback(async () => {
    try {
      const res = await api.get<{ login_url: string; oauth_callback_url?: string }>("/auth/kite/start");
      const loginUrl = String(res.data?.login_url || "").trim();
      if (!loginUrl) {
        setError("Kite login URL was not returned by the backend.");
        return false;
      }
      window.open(loginUrl, "_blank", "noopener,noreferrer");
      return true;
    } catch {
      setError("Unable to start Kite login. Check KITE_API_KEY and KITE_API_SECRET in backend .env.");
      return false;
    }
  }, []);

  const refreshKiteAuth = useCallback(async () => {
    try {
      const statusRes = await api.get<KiteAuthStatus>("/auth/kite/status");
      setKiteAuth(statusRes.data);
    } catch {
      /* backend may be down */
    }
  }, []);

  const refreshUpstoxAuth = useCallback(async () => {
    try {
      const statusRes = await api.get<UpstoxAuthStatus>("/auth/upstox/status");
      setUpstoxAuth(statusRes.data);
    } catch {
      /* backend may be down */
    }
  }, []);

  const chartData = useMemo(
    () =>
      regimes.map((r) => ({
        symbol: r.symbol,
        score: r.tier === "TIER_1" ? 3 : r.tier === "TIER_2" ? 2 : 1,
      })),
    [regimes],
  );

  return {
    health,
    status,
    regimes,
    events,
    tradingActivity,
    openPositions,
    recentClosed,
    instrumentTimeframeSettings,
    kiteAuth,
    upstoxAuth,
    savingTimeframeSymbol,
    savingBrokerProvider,
    savingKiteToken,
    savingUpstoxToken,
    tradeChart,
    tradeChartLoading,
    chartSessionDate,
    setChartSessionDate,
    chartData,
    loading,
    runningCycle,
    error,
    refreshData,
    runCycle,
    saveInstrumentTimeframeSetting,
    setBrokerProvider,
    saveKiteAccessToken,
    saveUpstoxAccessToken,
    startKiteConnect,
    refreshKiteAuth,
    refreshUpstoxAuth,
  };
}
