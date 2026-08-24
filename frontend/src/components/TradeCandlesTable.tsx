import type { TradeChartBar, TradeChartMarker } from "../types";
import { formatChartTime, formatNiftyPrice } from "../utils/tradeChart";
import { formatExitReason } from "../utils/tradingLog";

type Props = {
  bars: TradeChartBar[];
  markers: TradeChartMarker[];
  loading?: boolean;
};

function markerAtBar(barTime: string, markers: TradeChartMarker[]): TradeChartMarker | null {
  const target = new Date(barTime).getTime();
  let best: TradeChartMarker | null = null;
  let bestDiff = Number.POSITIVE_INFINITY;
  for (const m of markers) {
    const diff = Math.abs(new Date(m.time).getTime() - target);
    if (diff < bestDiff && diff <= 60_000) {
      bestDiff = diff;
      best = m;
    }
  }
  return best;
}

export function TradeCandlesTable({ bars, markers, loading }: Props) {
  if (loading && bars.length === 0) {
    return <p className="subtext trade-candles-table-empty">Loading 1m candles…</p>;
  }
  if (bars.length === 0) {
    return (
      <p className="subtext trade-candles-table-empty">
        No 1-minute candles for this date. Restart the bot during market hours so Kite syncs 1m data.
      </p>
    );
  }

  const rows = [...bars].reverse();

  return (
    <div className="trade-candles-table-wrap">
      <table className="trade-candles-table">
        <thead>
          <tr>
            <th>Time (IST)</th>
            <th>Open</th>
            <th>High</th>
            <th>Low</th>
            <th>Close</th>
            <th>Chg</th>
            <th>Trade</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((bar) => {
            const chg = bar.close - bar.open;
            const up = chg >= 0;
            const marker = markerAtBar(bar.time, markers);
            return (
              <tr key={bar.time} className={up ? "candle-row-up" : "candle-row-down"}>
                <td>{formatChartTime(bar.time, { showDate: false })}</td>
                <td>{formatNiftyPrice(bar.open)}</td>
                <td>{formatNiftyPrice(bar.high)}</td>
                <td>{formatNiftyPrice(bar.low)}</td>
                <td>{formatNiftyPrice(bar.close)}</td>
                <td className={up ? "chg-up" : "chg-down"}>
                  {up ? "+" : ""}
                  {chg.toFixed(2)}
                </td>
                <td>
                  {marker?.kind === "buy" ? (
                    <span className="trade-tag trade-tag-buy" title={`${marker.side} · ${marker.lots} lot(s)`}>
                      BUY
                    </span>
                  ) : null}
                  {marker?.kind === "sell" ? (
                    <span
                      className="trade-tag trade-tag-sell"
                      title={formatExitReason(marker.exit_reason)}
                    >
                      SELL
                    </span>
                  ) : null}
                  {!marker ? "—" : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
