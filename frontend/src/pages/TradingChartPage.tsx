import { useEffect } from "react";

import { TradingAccountTables } from "../components/TradingAccountTables";
import { TradingChartPanel } from "../components/TradingChartPanel";
import type { PositionSnapshot, TradingActivityRow } from "../types";

type Props = {
  openPositions: PositionSnapshot[];
  tradingActivity: TradingActivityRow[];
  chartSessionDate: string;
  onChartSessionDateChange: (date: string) => void;
  availableSymbols?: string[];
};

export function TradingChartPage({
  openPositions,
  tradingActivity,
  chartSessionDate,
  onChartSessionDateChange,
  availableSymbols,
}: Props) {
  useEffect(() => {
    window.scrollTo(0, 0);
    document.documentElement.scrollLeft = 0;
    document.body.scrollLeft = 0;
  }, []);

  return (
    <div className="trading-chart-page">
      <TradingChartPanel
        sessionDate={chartSessionDate}
        onSessionDateChange={onChartSessionDateChange}
        availableSymbols={availableSymbols}
      />
      <TradingAccountTables openPositions={openPositions} tradingActivity={tradingActivity} />
    </div>
  );
}
