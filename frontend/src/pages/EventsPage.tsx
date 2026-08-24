import { useMemo, useState } from "react";

import type { SystemEvent } from "../types";

type Props = {
  events: SystemEvent[];
};

export function EventsPage({ events }: Props) {
  const [eventTypeFilter, setEventTypeFilter] = useState("ALL");
  const [symbolFilter, setSymbolFilter] = useState("ALL");
  const [timeframeFilter, setTimeframeFilter] = useState("ALL");
  const [searchFilter, setSearchFilter] = useState("");

  const eventTypeOptions = useMemo(
    () => ["ALL", ...Array.from(new Set(events.map((e) => e.event_type))).sort()],
    [events],
  );
  const symbolOptions = useMemo(
    () =>
      [
        "ALL",
        ...Array.from(
          new Set(events.map((e) => String(e.payload?.symbol ?? "")).filter(Boolean)),
        ).sort(),
      ],
    [events],
  );
  const timeframeOptions = useMemo(
    () =>
      [
        "ALL",
        ...Array.from(
          new Set(events.map((e) => String(e.payload?.timeframe ?? "")).filter(Boolean)),
        ).sort(),
      ],
    [events],
  );

  const filteredEvents = useMemo(
    () =>
      events.filter((event) => {
        if (eventTypeFilter !== "ALL" && event.event_type !== eventTypeFilter) return false;
        if (symbolFilter !== "ALL" && String(event.payload?.symbol ?? "") !== symbolFilter) return false;
        if (timeframeFilter !== "ALL" && String(event.payload?.timeframe ?? "") !== timeframeFilter) return false;
        if (searchFilter.trim()) {
          const blob = `${event.event_type} ${JSON.stringify(event.payload)}`.toLowerCase();
          if (!blob.includes(searchFilter.trim().toLowerCase())) return false;
        }
        return true;
      }),
    [eventTypeFilter, symbolFilter, timeframeFilter, searchFilter, events],
  );

  return (
    <section className="panel">
      <div className="chips" style={{ marginBottom: "12px" }}>
        <span className="chip chip-live">Live · 3s</span>
        <span className="chip">Total: {events.length}</span>
        <span className="chip">Filtered: {filteredEvents.length}</span>
        <span className="chip">Types: {eventTypeOptions.length - 1}</span>
        <span className="chip">Symbols: {symbolOptions.length - 1}</span>
      </div>
      <div className="filters-grid">
        <label>
          Event Type
          <select value={eventTypeFilter} onChange={(e) => setEventTypeFilter(e.target.value)}>
            {eventTypeOptions.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Symbol
          <select value={symbolFilter} onChange={(e) => setSymbolFilter(e.target.value)}>
            {symbolOptions.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Timeframe
          <select value={timeframeFilter} onChange={(e) => setTimeframeFilter(e.target.value)}>
            {timeframeOptions.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Search
          <input
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
            placeholder="Search payload text..."
          />
        </label>
      </div>

      <div className="events-table-wrap">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Type</th>
              <th>Symbol</th>
              <th>Timeframe</th>
              <th>Tier</th>
              <th>Direction</th>
              <th>Candles</th>
              <th>Gaps</th>
              <th>Latency</th>
            </tr>
          </thead>
          <tbody>
            {filteredEvents.length === 0 ? (
              <tr>
                <td colSpan={9}>No events match selected filters.</td>
              </tr>
            ) : (
              filteredEvents.map((event) => (
                <tr key={event.id}>
                  <td>
                    <strong>{new Date(event.event_time).toLocaleTimeString()}</strong>
                    <div className="subtext">{new Date(event.event_time).toLocaleDateString()}</div>
                  </td>
                  <td>
                    <span className="event-tag">{event.event_type.replaceAll("_", " ")}</span>
                  </td>
                  <td>{String(event.payload?.symbol ?? "-")}</td>
                  <td>{String(event.payload?.timeframe ?? "-")}</td>
                  <td>{String(event.payload?.tier ?? "-")}</td>
                  <td>{String(event.payload?.macro_direction ?? "-")}</td>
                  <td>{String(event.payload?.candles_synced ?? "-")}</td>
                  <td>{String(event.payload?.gaps ?? "-")}</td>
                  <td>{String(event.payload?.late_seconds ?? "-")}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
