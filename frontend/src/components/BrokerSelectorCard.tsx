import type { BrokerProvider } from "../types";

type Props = {
  currentProvider: BrokerProvider | null;
  saving: boolean;
  kiteConnected: boolean;
  upstoxConnected: boolean;
  onSelectProvider: (provider: BrokerProvider) => Promise<boolean>;
};

const OPTIONS: Array<{
  provider: BrokerProvider;
  title: string;
  description: string;
  note: string;
}> = [
  {
    provider: "kite",
    title: "Kite",
    description: "Zerodha execution",
    note: "Uses KITE_API_KEY + KITE_ACCESS_TOKEN",
  },
  {
    provider: "upstox",
    title: "Upstox",
    description: "Upstox execution",
    note: "Uses UPSTOX_API_KEY + UPSTOX_ACCESS_TOKEN",
  },
  {
    provider: "dhan",
    title: "Dhan",
    description: "DhanHQ execution",
    note: "Uses DHAN_CLIENT_ID + DHAN_ACCESS_TOKEN",
  },
];

export function BrokerSelectorCard({
  currentProvider,
  saving,
  kiteConnected,
  upstoxConnected,
  onSelectProvider,
}: Props) {
  return (
    <section className="panel broker-selector-card">
      <div className="panel-head broker-selector-card__head">
        <div>
          <p className="settings-page__eyebrow">Execution broker</p>
          <h3>Choose where live orders go</h3>
          <p className="subtext settings-page__lead">
            Pick one active broker. The other connections can stay logged in, but the bot will place orders only
            through the selected provider.
          </p>
        </div>
        <span className="panel-badge panel-badge--dark">
          Active: {currentProvider ? currentProvider.toUpperCase() : "KITE"}
        </span>
      </div>

      <div className="broker-selector-card__grid">
        {OPTIONS.map((option) => {
          const active = currentProvider === option.provider;
          const connected =
            option.provider === "kite"
              ? kiteConnected
              : option.provider === "upstox"
                ? upstoxConnected
                : false;
          return (
            <button
              key={option.provider}
              type="button"
              className={`broker-selector-card__option ${active ? "is-active" : ""}`}
              disabled={saving}
              onClick={async () => {
                if (active) return;
                await onSelectProvider(option.provider);
              }}
            >
              <div className="broker-selector-card__option-head">
                <span className="broker-selector-card__option-title">{option.title}</span>
                <span className={`broker-selector-card__status ${active ? "is-active" : connected ? "is-ready" : "is-idle"}`}>
                  {active ? "Selected" : connected ? "Connected" : option.provider === "dhan" ? "Env only" : "Not connected"}
                </span>
              </div>
              <div className="broker-selector-card__option-copy">
                <span>{option.description}</span>
                <small>{option.note}</small>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
