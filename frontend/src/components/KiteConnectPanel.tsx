import { useEffect, useState } from "react";

import type { KiteAuthStatus } from "../types";
import { readKiteConnectPanelOpen, writeKiteConnectPanelOpen } from "../utils/uiPreferences";

type Props = {
  kiteAuth: KiteAuthStatus | null;
  savingKiteToken: boolean;
  onSaveKiteAccessToken: (accessToken: string) => Promise<boolean>;
  onStartKiteConnect: () => Promise<boolean>;
  onRefreshKiteAuth: () => Promise<void>;
  oauthMessage: string | null;
  onClearOauthMessage: () => void;
  isActiveBroker?: boolean;
};

function formatUpdatedAt(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function KiteConnectPanel({
  kiteAuth,
  savingKiteToken,
  onSaveKiteAccessToken,
  onStartKiteConnect,
  onRefreshKiteAuth,
  oauthMessage,
  onClearOauthMessage,
  isActiveBroker = false,
}: Props) {
  const [open, setOpen] = useState(() => readKiteConnectPanelOpen(true));
  const [manualOpen, setManualOpen] = useState(false);
  const [kiteTokenInput, setKiteTokenInput] = useState("");
  const [localMsg, setLocalMsg] = useState<string | null>(null);
  const [startingKiteConnect, setStartingKiteConnect] = useState(false);
  const [awaitingOAuth, setAwaitingOAuth] = useState(false);
  const [showToken, setShowToken] = useState(false);

  const tokenInvalid = Boolean(kiteAuth?.token_present && kiteAuth?.token_valid === false);
  const connected = Boolean(kiteAuth?.token_present && kiteAuth?.token_valid);
  const credentialsReady = Boolean(kiteAuth?.api_key_present && kiteAuth?.api_secret_present);
  const displayMsg = tokenInvalid
    ? kiteAuth?.token_validation_error
      ? `Kite token is stored, but validation failed: ${kiteAuth.token_validation_error}`
      : "Kite token is stored, but backend validation failed. Reconnect or paste a fresh token."
    : oauthMessage || localMsg;
  const statusLabel = tokenInvalid ? "Token invalid" : connected ? "Connected" : "Not connected";
  const statusClass = tokenInvalid ? "is-invalid" : connected ? "is-connected" : "is-disconnected";

  useEffect(() => {
    writeKiteConnectPanelOpen(open);
  }, [open]);

  useEffect(() => {
    if (!awaitingOAuth) return;
    const timer = window.setInterval(() => {
      void onRefreshKiteAuth();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [awaitingOAuth, onRefreshKiteAuth]);

  useEffect(() => {
    if (!awaitingOAuth || !connected) return;
    setAwaitingOAuth(false);
    setLocalMsg("Kite connected successfully. Token saved in the database.");
  }, [awaitingOAuth, connected]);

  useEffect(() => {
    const onFocus = () => {
      if (awaitingOAuth) void onRefreshKiteAuth();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [awaitingOAuth, onRefreshKiteAuth]);

  return (
    <section className={`kite-connect-panel ${open ? "is-open" : "is-collapsed"}`}>
      <button
        type="button"
        className="kite-connect-panel__header"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
      >
        <div className="kite-connect-panel__brand">
          <span className="kite-connect-panel__logo" aria-hidden="true">
            K
          </span>
          <div>
            <p className="kite-connect-panel__eyebrow">Broker connection</p>
            <h3 className="kite-connect-panel__title">Zerodha Kite</h3>
          </div>
        </div>
        <div className="kite-connect-panel__header-meta">
          <span className={`kite-connect-panel__broker-chip ${isActiveBroker ? "is-active" : "is-standby"}`}>
            {isActiveBroker ? "Active broker" : "Standby"}
          </span>
          <span className={`kite-connect-panel__status ${statusClass}`}>
            <span className="kite-connect-panel__status-dot" aria-hidden="true" />
            {statusLabel}
          </span>
          <span className="kite-connect-panel__chevron" aria-hidden="true">
            {open ? "▾" : "▸"}
          </span>
        </div>
      </button>

      {open ? (
        <div className="kite-connect-panel__body">
          <div className="kite-connect-panel__hero">
            <div>
              <p className="kite-connect-panel__lead">
                Link your Kite account once per day. The access token is stored securely in the database and
                survives browser restarts.
              </p>
              {tokenInvalid ? (
                <p className="kite-connect-panel__lead kite-connect-panel__lead--alert">
                  The backend is rejecting the stored token. Reconnect or replace the access token before the bot
                  can trade.
                </p>
              ) : null}
              <ul className="kite-connect-panel__facts">
                <li>Opens Zerodha login in a new tab</li>
                <li>Token auto-saves after successful login</li>
                <li>Manual paste available below if needed</li>
              </ul>
            </div>
            <div className="kite-connect-panel__actions">
              <button
                type="button"
                className="btn kite-connect-panel__connect-btn"
                disabled={startingKiteConnect || !credentialsReady}
                onClick={async () => {
                  onClearOauthMessage();
                  setLocalMsg(null);
                  setStartingKiteConnect(true);
                  setAwaitingOAuth(true);
                  const ok = await onStartKiteConnect();
                  setStartingKiteConnect(false);
                  if (!ok) {
                    setAwaitingOAuth(false);
                    setLocalMsg("Could not start Kite login. Check API key and secret in backend .env.");
                  } else {
                    setLocalMsg("Complete login in the new tab. This page will update automatically.");
                  }
                }}
              >
                {startingKiteConnect ? "Opening Kite..." : "Connect Kite"}
              </button>
              {!credentialsReady ? (
                <p className="kite-connect-panel__hint">Set KITE_API_KEY and KITE_API_SECRET in backend .env first.</p>
              ) : null}
            </div>
          </div>

          <div className="kite-connect-panel__meta-grid">
            <div className="kite-connect-panel__meta-card">
              <span className="kite-connect-panel__meta-label">Storage</span>
              <strong>{kiteAuth?.token_source === "database" ? "Database" : kiteAuth?.token_source ?? "—"}</strong>
            </div>
            <div className="kite-connect-panel__meta-card">
              <span className="kite-connect-panel__meta-label">Last updated</span>
              <strong>{formatUpdatedAt(kiteAuth?.updated_at_utc)}</strong>
            </div>
            <div className="kite-connect-panel__meta-card kite-connect-panel__meta-card--wide">
              <span className="kite-connect-panel__meta-label">OAuth redirect URL</span>
              <code>{kiteAuth?.oauth_callback_url || "Set KITE_OAUTH_CALLBACK_URL in backend .env"}</code>
            </div>
          </div>

          <div className="kite-connect-panel__manual">
            <button
              type="button"
              className="kite-connect-panel__manual-toggle"
              onClick={() => setManualOpen((prev) => !prev)}
              aria-expanded={manualOpen}
            >
              <span>Manual token entry</span>
              <span aria-hidden="true">{manualOpen ? "▾" : "▸"}</span>
            </button>
            {manualOpen ? (
              <div className="kite-connect-panel__manual-body">
                <p className="subtext">
                  Paste a token from <code>scripts/kite_generate_access_token.py</code> if OAuth is unavailable.
                  Saving replaces any previous token in the database.
                </p>
                <div className="kite-connect-panel__token-row">
                  <div className="kite-connect-panel__token-input-wrap">
                    <input
                      type={showToken ? "text" : "password"}
                      value={kiteTokenInput}
                      onChange={(e) => setKiteTokenInput(e.target.value)}
                      placeholder="Paste KITE_ACCESS_TOKEN"
                      autoComplete="off"
                      spellCheck={false}
                    />
                    <button
                      type="button"
                      className="kite-connect-panel__token-visibility"
                      onClick={() => setShowToken((prev) => !prev)}
                      aria-label={showToken ? "Hide access token" : "Show access token"}
                      title={showToken ? "Hide token" : "Show token"}
                    >
                      {showToken ? (
                        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                          <path
                            fill="currentColor"
                            d="M12 6.5c3.79 0 7.17 2.13 8.82 5.5-1.65 3.37-5.03 5.5-8.82 5.5S4.83 15.37 3.18 12C4.83 8.63 8.21 6.5 12 6.5m0-2C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5C21.27 7.61 17 4.5 12 4.5zm0 5a2.5 2.5 0 0 1 0 5 2.5 2.5 0 0 1 0-5z"
                          />
                        </svg>
                      ) : (
                        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                          <path
                            fill="currentColor"
                            d="M12 6.5c3.79 0 7.17 2.13 8.82 5.5-.96 1.97-2.44 3.55-4.18 4.55L15 13.03c.63-.31 1.2-.74 1.67-1.25.97-1.05 1.65-2.35 1.93-3.78-.28-1.43-.96-2.73-1.93-3.78-.47-.51-1.04-.94-1.67-1.25l-1.36 1.48C9.56 10.05 8.08 11.63 7.12 13.6 8.77 10.23 12.15 8.1 16 8.1c.69 0 1.36.08 2 .23l1.52-1.65C18.2 6.28 17.13 6 16 6c-4.42 0-8.27 2.48-10 6 1.01 2.04 2.67 3.72 4.71 4.78l1.29-1.4zm9.29 11.29-1.41 1.41-3.12-3.39C15.36 16.85 13.74 17.1 12 17.1c-3.79 0-7.17-2.13-8.82-5.5 1.01-2.06 2.58-3.74 4.52-4.81L3.71 4.71 5.12 3.3l18 18-1.41 1.41z"
                          />
                        </svg>
                      )}
                    </button>
                  </div>
                  <button
                    type="button"
                    className="btn kite-connect-panel__save-btn"
                    disabled={savingKiteToken || kiteTokenInput.trim().length < 10}
                    onClick={async () => {
                      onClearOauthMessage();
                      const ok = await onSaveKiteAccessToken(kiteTokenInput.trim());
                      if (ok) {
                        setKiteTokenInput("");
                        setShowToken(false);
                        setLocalMsg("Kite access token saved to the database.");
                      } else {
                        setLocalMsg("Failed to save Kite token.");
                      }
                    }}
                  >
                    {savingKiteToken ? "Saving..." : "Save token"}
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          {displayMsg ? (
            <p
              className={`kite-connect-panel__message ${
                tokenInvalid ? "is-error" : connected ? "is-success" : ""
              }`}
            >
              {displayMsg}
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
