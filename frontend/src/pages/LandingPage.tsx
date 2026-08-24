import {
  Activity,
  ArrowRight,
  BarChart3,
  CandlestickChart,
  CheckCircle2,
  Gauge,
  KeyRound,
  Radar,
  Settings2,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { NavLink } from "react-router-dom";

const highlights = [
  { label: "Regime intelligence", value: "4H / 2H / 1H / 15m" },
  { label: "Execution stack", value: "Kite, Dhan, Upstox ready" },
  { label: "Risk controls", value: "Stops, targets, exits" },
];

const featureCards = [
  {
    icon: Radar,
    title: "Signal Quality Engine",
    text: "Macro direction, ATR tiers, Ichimoku context, confirmation gates, and lower-timeframe alignment in one controlled workflow.",
  },
  {
    icon: ShieldCheck,
    title: "Risk First Controls",
    text: "Per-instrument stop logic, target presets, theta exits, session cutoffs, and trade enablement from one settings console.",
  },
  {
    icon: CandlestickChart,
    title: "TradingView Style Charts",
    text: "Live candles, entries, exits, price lines, session filters, and symbol switching built for fast visual inspection.",
  },
  {
    icon: Workflow,
    title: "Broker Operations",
    text: "A single operating layer for connected providers, auth status, runtime state, and execution readiness.",
  },
  {
    icon: Activity,
    title: "Audit Grade Logs",
    text: "Trade history, signal decisions, order events, and raw payload visibility for review and debugging.",
  },
  {
    icon: Gauge,
    title: "Live Command Center",
    text: "Run cycles, refresh data, inspect regime health, and monitor the trading loop from a professional command center.",
  },
];

const workflow = [
  "Market data sync",
  "Regime classification",
  "Signal checklist",
  "Risk validation",
  "Broker execution",
  "Audit trail",
];

const setupSteps = [
  {
    title: "Connect your broker",
    text: "Open Settings, choose Kite, Dhan, or Upstox, then save the required API key, access token, or login connection.",
  },
  {
    title: "Configure instruments",
    text: "Set macro timeframe, ATR source, trade enablement, confirmation timeframes, fixed stops, targets, and exit rules.",
  },
  {
    title: "Run the platform",
    text: "Use the dashboard to run a cycle, verify the signal checklist, monitor charts, and review signal logs before going live.",
  },
];

export function LandingPage() {
  return (
    <div className="landing-page">
      <section className="landing-hero" aria-labelledby="landing-title">
        <div className="landing-hero__copy">
          <span className="landing-kicker">Automated trading command center</span>
          <h1 id="landing-title">TradeNest</h1>
          <p>
            A professional trading platform for monitoring regime signals, broker readiness,
            risk controls, live charts, execution activity, and signal audit logs from one command center.
          </p>
          <div className="landing-actions">
            <NavLink className="landing-primary" to="/dashboard">
              Open platform <ArrowRight size={18} />
            </NavLink>
            <NavLink className="landing-secondary" to="/trading-chart">
              View charts <CandlestickChart size={18} />
            </NavLink>
          </div>
        </div>

        <div className="landing-terminal" aria-label="Platform preview">
          <div className="landing-terminal__top">
            <span />
            <span />
            <span />
            <strong>LIVE REGIME</strong>
          </div>
          <div className="landing-terminal__chart">
            {Array.from({ length: 34 }, (_, idx) => (
              <span
                key={idx}
                className={idx % 5 === 0 || idx % 7 === 0 ? "is-red" : "is-green"}
                style={{ height: `${28 + ((idx * 17) % 86)}px` }}
              />
            ))}
          </div>
          <div className="landing-terminal__rows">
            {["NIFTY", "SENSEX", "GOLD", "GOLD MINI"].map((symbol, idx) => (
              <div key={symbol} className="landing-terminal__row">
                <span>{symbol}</span>
                <strong>{idx === 1 ? "Bearish" : "Bullish"}</strong>
                <em>{idx === 2 ? "Tier 2" : "Tier 1"}</em>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="landing-highlights" aria-label="Platform highlights">
        {highlights.map((item) => (
          <div key={item.label} className="landing-highlight">
            <span>{item.label}</span>
            <strong>{item.value}</strong>
          </div>
        ))}
      </section>

      <section className="landing-section">
        <div className="landing-section__head">
          <span className="landing-kicker">Product strengths</span>
          <h2>Built for serious trading operations</h2>
        </div>
        <div className="landing-feature-grid">
          {featureCards.map(({ icon: Icon, title, text }) => (
            <article key={title} className="landing-feature-card">
              <span className="landing-feature-card__icon">
                <Icon size={21} />
              </span>
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-workflow">
        <div>
          <span className="landing-kicker">Execution flow</span>
          <h2>From signal to review</h2>
        </div>
        <div className="landing-workflow__steps">
          {workflow.map((item) => (
            <span key={item}>
              <CheckCircle2 size={16} />
              {item}
            </span>
          ))}
        </div>
        <div className="landing-workflow__seal">
          <ShieldCheck size={18} />
          Built for disciplined setup, controlled execution, and clear post-trade review.
        </div>
      </section>

      <section className="landing-section landing-setup">
        <div className="landing-section__head">
          <span className="landing-kicker">Quick start</span>
          <h2>Connect, configure, and start monitoring</h2>
        </div>
        <div className="landing-setup-grid">
          {setupSteps.map((step, idx) => (
            <article key={step.title} className="landing-setup-card">
              <span className="landing-setup-card__index">{idx + 1}</span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </article>
          ))}
        </div>
        <div className="landing-setup-actions">
          <NavLink className="landing-primary" to="/settings">
            Open settings <Settings2 size={18} />
          </NavLink>
          <NavLink className="landing-secondary" to="/signal-checklist">
            Check signals <KeyRound size={18} />
          </NavLink>
        </div>
      </section>

      <section className="landing-cta">
        <div>
          <BarChart3 size={26} />
          <h2>Enter the trading terminal</h2>
          <p>Launch the dashboard to monitor live symbols, signals, positions, and system events.</p>
        </div>
        <NavLink className="landing-primary" to="/dashboard">
          Open dashboard <ArrowRight size={18} />
        </NavLink>
      </section>
    </div>
  );
}
