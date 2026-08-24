import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { BrokerSelectorCard } from "../components/BrokerSelectorCard";
import { InstrumentTimeframeSettingsCard } from "../components/InstrumentTimeframeSettingsCard";
import { KiteConnectPanel } from "../components/KiteConnectPanel";
import { UpstoxConnectPanel } from "../components/UpstoxConnectPanel";
import type {
  HealthResponse,
  InstrumentTimeframeSetting,
  KiteAuthStatus,
  PositionSnapshot,
  RegimeResponse,
  StatusResponse,
  UpstoxAuthStatus,
} from "../types";

type Props = {
  health: HealthResponse | null;
  status: StatusResponse | null;
  regimes: RegimeResponse[];
  openPositions: PositionSnapshot[];
  recentClosed: PositionSnapshot[];
  instrumentTimeframeSettings: InstrumentTimeframeSetting[];
  kiteAuth: KiteAuthStatus | null;
  upstoxAuth: UpstoxAuthStatus | null;
  savingKiteToken: boolean;
  savingUpstoxToken: boolean;
  savingTimeframeSymbol: string | null;
  onSaveTimeframeSetting: (symbol: string, setting: InstrumentTimeframeSetting) => Promise<boolean>;
  onSaveKiteAccessToken: (accessToken: string) => Promise<boolean>;
  onSaveUpstoxAccessToken: (accessToken: string) => Promise<boolean>;
  onStartKiteConnect: () => Promise<boolean>;
  onRefreshKiteAuth: () => Promise<void>;
  onRefreshUpstoxAuth: () => Promise<void>;
  onSetBrokerProvider: (provider: "kite" | "dhan" | "upstox") => Promise<boolean>;
  savingBrokerProvider: boolean;
};

export function SettingsPage({
  health,
  status,
  regimes,
  openPositions,
  recentClosed,
  instrumentTimeframeSettings,
  kiteAuth,
  upstoxAuth,
  savingKiteToken,
  savingUpstoxToken,
  savingTimeframeSymbol,
  onSaveTimeframeSetting,
  onSaveKiteAccessToken,
  onSaveUpstoxAccessToken,
  onStartKiteConnect,
  onRefreshKiteAuth,
  onRefreshUpstoxAuth,
  onSetBrokerProvider,
  savingBrokerProvider,
}: Props) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [oauthMessage, setOauthMessage] = useState<string | null>(null);

  useEffect(() => {
    const kite = searchParams.get("kite");
    if (!kite) return;
    if (kite === "connected") {
      setOauthMessage("Kite connected in this tab. Token saved in the database — you can close this tab.");
      void onRefreshKiteAuth();
    } else if (kite === "error") {
      const detail = searchParams.get("kite_detail");
      setOauthMessage(detail ? `Kite login failed: ${detail}` : "Kite login failed.");
    }
    const next = new URLSearchParams(searchParams);
    next.delete("kite");
    next.delete("kite_detail");
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams, onRefreshKiteAuth]);

  const trackedSymbols = (instrumentTimeframeSettings.length
    ? instrumentTimeframeSettings.map((setting) => setting.symbol)
    : health?.symbols?.length
      ? health.symbols
      : regimes.map((r) => r.symbol)
  ).filter((sym, idx, arr) => arr.indexOf(sym) === idx);
  const regimeBySymbol = new Map(regimes.map((r) => [r.symbol, r]));
  const settingsBySymbol = new Map(instrumentTimeframeSettings.map((s) => [s.symbol, s]));
  const openCountBySymbol = openPositions.reduce((acc, pos) => {
    acc.set(pos.symbol, (acc.get(pos.symbol) ?? 0) + 1);
    return acc;
  }, new Map<string, number>());
  const closedCountBySymbol = recentClosed.reduce((acc, pos) => {
    acc.set(pos.symbol, (acc.get(pos.symbol) ?? 0) + 1);
    return acc;
  }, new Map<string, number>());
  return (
    <div className="settings-page-stack">
      <BrokerSelectorCard
        currentProvider={health?.broker?.provider ?? null}
        saving={savingBrokerProvider}
        kiteConnected={Boolean(kiteAuth?.token_present && kiteAuth?.token_valid)}
        upstoxConnected={Boolean(upstoxAuth?.token_present)}
        onSelectProvider={onSetBrokerProvider}
      />

      <KiteConnectPanel
        kiteAuth={kiteAuth}
        savingKiteToken={savingKiteToken}
        onSaveKiteAccessToken={onSaveKiteAccessToken}
        onStartKiteConnect={onStartKiteConnect}
        onRefreshKiteAuth={onRefreshKiteAuth}
        oauthMessage={oauthMessage}
        onClearOauthMessage={() => setOauthMessage(null)}
        isActiveBroker={(health?.broker?.provider ?? "kite") === "kite"}
      />

      <UpstoxConnectPanel
        upstoxAuth={upstoxAuth}
        savingUpstoxToken={savingUpstoxToken}
        onSaveUpstoxAccessToken={onSaveUpstoxAccessToken}
        onRefreshUpstoxAuth={onRefreshUpstoxAuth}
        isActiveBroker={(health?.broker?.provider ?? "kite") === "upstox"}
      />

      <section className="panel settings-page">
        <div className="panel-head settings-page__head">
          <div>
            <p className="settings-page__eyebrow">Settings</p>
            <h3>Instrument controls</h3>
            <p className="subtext settings-page__lead">
              Adjust per-symbol macro direction, confirmation toggles, base ATR source, and risk exits from one place.
            </p>
          </div>
          <span className="panel-badge">{status?.loop_running ? "Live loop on" : "Loop off"}</span>
        </div>

        <div className="settings-manual-card">
          <div className="settings-manual-card__title">Quick manual</div>
          <div className="settings-manual-card__body">
            <span>Risk defaults stay off until you pick a preset.</span>
            <span>Scroll right in stop loss or target price to reach higher percentages.</span>
            <span>Confirmation Timeframes control which lower TFs must align before a trade.</span>
          </div>
        </div>

        <div className="instrument-grid">
          {trackedSymbols.length === 0 ? (
            <p className="subtext">No instruments tracked yet.</p>
          ) : (
            trackedSymbols.map((symbol) => {
              const regime = regimeBySymbol.get(symbol);
              const openCount = openCountBySymbol.get(symbol) ?? 0;
              const closedCount = closedCountBySymbol.get(symbol) ?? 0;
              const setting =
                settingsBySymbol.get(symbol) ??
                ({
                  symbol,
                  use_4h_macro: true,
                  use_2h_macro: false,
                  use_1h_macro: false,
                  use_1d_macro: false,
                  use_4h: true,
                  use_2h: false,
                  use_1h: true,
                  use_15m: true,
                  use_10m: false,
                  use_1m: false,
                  trade_enabled: true,
                  use_fixed_stop_loss: false,
                  fixed_stop_loss_pct: 0,
                  use_fixed_target_price: false,
                  fixed_target_price_pct: 0,
                  theta_flat_exit_minutes: null,
                  theta_flat_exit_max_r: null,
                  universal_under_half_r_wait_minutes: null,
                  universal_under_half_r_min_r: null,
                  base_atr_timeframe: "5m",
                  updated_at: null,
                } satisfies InstrumentTimeframeSetting);
              return (
                <InstrumentTimeframeSettingsCard
                  key={symbol}
                  setting={setting}
                  regime={regime}
                  openCount={openCount}
                  closedCount={closedCount}
                  saving={savingTimeframeSymbol === symbol}
                  onSave={onSaveTimeframeSetting}
                />
              );
            })
          )}
        </div>
      </section>
    </div>
  );
}
