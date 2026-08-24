import { NavLink } from "react-router-dom";

import { APP_ROUTES } from "../routes";

export function FloatingNav() {
  return (
    <nav className="floating-nav" aria-label="Main navigation">
      <div className="floating-nav-pillar">
        <div className="floating-nav-inner">
          <div className="floating-nav-brand">
            <span className="floating-nav-brand-title">Trading Bot</span>
            <span className="floating-nav-brand-sub">NIFTY · SENSEX · GOLD</span>
          </div>
          <div className="floating-nav-links">
            {APP_ROUTES.map(({ path, label, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                title={label}
                aria-label={label}
                className={({ isActive }) => `floating-nav-link ${isActive ? "active" : ""}`}
              >
                <span className="floating-nav-icon">
                  <Icon size={18} strokeWidth={2.25} />
                </span>
                <span className="floating-nav-label">{label}</span>
              </NavLink>
            ))}
          </div>
        </div>
      </div>
    </nav>
  );
}
