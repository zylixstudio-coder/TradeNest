import { Navigate, Route, Routes } from "react-router-dom";

import { Topbar } from "./components/Topbar";
import { useBotData } from "./hooks/useBotData";
import { DashboardPage } from "./pages/DashboardPage";
import { EventsPage } from "./pages/EventsPage";
import { LandingPage } from "./pages/LandingPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignalLogsPage } from "./pages/SignalLogsPage";
import { SignalPreviewPage } from "./pages/SignalPreviewPage";
import { TradingChartPage } from "./pages/TradingChartPage";
import { TradingLogPage } from "./pages/TradingLogPage";

function App() {
  const {
    health,
    status,
    regimes,
    events,
    tradingActivity,
    openPositions,
    recentClosed,
    instrumentTimeframeSettings,
    kiteAuth,
    savingKiteToken,
    upstoxAuth,
    savingUpstoxToken,
    savingBrokerProvider,
    savingTimeframeSymbol,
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
  } = useBotData();

  return (
    <div className="layout">
      <main className="content">
        <Topbar
          status={status}
          loading={loading}
          runningCycle={runningCycle}
          refreshData={refreshData}
          runCycle={runCycle}
        />

        {error ? <div className="error">{error}</div> : null}

        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route
            path="/dashboard"
            element={
              <DashboardPage
                health={health}
                status={status}
                regimes={regimes}
                events={events}
                chartData={chartData}
                openPositions={openPositions}
                recentClosed={recentClosed}
              />
            }
          />
          <Route
            path="/settings"
            element={
              <SettingsPage
                health={health}
                status={status}
                regimes={regimes}
                openPositions={openPositions}
                recentClosed={recentClosed}
                instrumentTimeframeSettings={instrumentTimeframeSettings}
                kiteAuth={kiteAuth}
                savingKiteToken={savingKiteToken}
                upstoxAuth={upstoxAuth}
                savingUpstoxToken={savingUpstoxToken}
                savingTimeframeSymbol={savingTimeframeSymbol}
                onSaveTimeframeSetting={saveInstrumentTimeframeSetting}
                onSaveKiteAccessToken={saveKiteAccessToken}
                onSaveUpstoxAccessToken={saveUpstoxAccessToken}
                onStartKiteConnect={startKiteConnect}
                onRefreshKiteAuth={refreshKiteAuth}
                onRefreshUpstoxAuth={refreshUpstoxAuth}
                onSetBrokerProvider={setBrokerProvider}
                savingBrokerProvider={savingBrokerProvider}
              />
            }
          />
          <Route
            path="/trading-chart"
            element={
              <TradingChartPage
                openPositions={openPositions}
                tradingActivity={tradingActivity}
                chartSessionDate={chartSessionDate}
                onChartSessionDateChange={setChartSessionDate}
                availableSymbols={health?.symbols}
              />
            }
          />
          <Route path="/events" element={<EventsPage events={events} />} />
          <Route
            path="/trade-log"
            element={
              <TradingLogPage
                tradingActivity={tradingActivity}
                availableSymbols={health?.symbols}
              />
            }
          />
          <Route
            path="/signal-checklist"
            element={<SignalPreviewPage health={health} regimes={regimes} />}
          />
          <Route path="/signal-logs" element={<SignalLogsPage events={events} />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export default App;
