import { Gem, PlayCircle, RefreshCw } from "lucide-react";
import { NavLink } from "react-router-dom";

import { APP_ROUTES } from "../routes";
import type { StatusResponse } from "../types";

type Props = {
  status: StatusResponse | null;
  loading: boolean;
  runningCycle: boolean;
  refreshData: () => Promise<void>;
  runCycle: () => Promise<void>;
};

export function Topbar({ status, loading, runningCycle, refreshData, runCycle }: Props) {
  return (
    <header className="header topbar-shell">
      <div className="topbar-brand-block">
        <div className="topbar-brand">
          <span className="topbar-brand-mark" aria-hidden="true">
            <Gem size={18} strokeWidth={2.2} />
          </span>
          <div className="topbar-brand-copy">
            <span className="topbar-brand-title">TradeNest</span>
            <span className="topbar-brand-sub">Trading command center</span>
          </div>
        </div>
      </div>

      <nav className="topbar-nav" aria-label="Main navigation">
        {APP_ROUTES.map(({ path, label, icon: Icon }) => (
          <NavLink
            key={path}
            to={path}
            className={({ isActive }) => `topbar-nav-link ${isActive ? "active" : ""}`}
            aria-label={label}
            title={label}
            data-label={label}
          >
            <span className="topbar-nav-icon" aria-hidden="true">
              <Icon size={18} strokeWidth={2.25} />
            </span>
            <span className="topbar-nav-label">{label}</span>
            <span className="topbar-nav-tooltip" aria-hidden="true">
              {label}
            </span>
          </NavLink>
        ))}
      </nav>

      <div className="topbar-actions">
        <span className={`topbar-live-pill ${status?.loop_running ? "topbar-live-pill--on" : "topbar-live-pill--off"}`}>
          <span className="topbar-live-dot" />
          <span>{status?.loop_running ? "Live" : "Offline"}</span>
        </span>
        <button type="button" className="btn topbar-action topbar-action--soft" onClick={() => void refreshData()} disabled={loading}>
          <RefreshCw size={16} /> Refresh
        </button>
        <button type="button" className="btn topbar-action topbar-action--solid" onClick={() => void runCycle()} disabled={runningCycle}>
          <PlayCircle size={16} /> Run Cycle
        </button>
      </div>
    </header>
  );
}
