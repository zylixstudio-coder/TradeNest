import { useEffect, useState } from "react";

import { ChevronIcon } from "./ChevronIcon";
import type { UpstoxAuthStatus } from "../types";
import { readUpstoxConnectPanelOpen, writeUpstoxConnectPanelOpen } from "../utils/uiPreferences";

type Props = {
  upstoxAuth: UpstoxAuthStatus | null;
  savingUpstoxToken: boolean;
  onSaveUpstoxAccessToken: (accessToken: string) => Promise<boolean>;
  onRefreshUpstoxAuth: () => Promise<void>;
  isActiveBroker?: boolean;
};

function formatUpdatedAt(iso: string | null | undefined): string {
  if (!iso) return "-";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function UpstoxConnectPanel({
  upstoxAuth,
  savingUpstoxToken,
  onSaveUpstoxAccessToken,
  onRefreshUpstoxAuth,
  isActiveBroker = false,
}: Props) {
  const [open, setOpen] = useState(() => readUpstoxConnectPanelOpen(true));
  const [manualOpen, setManualOpen] = useState(false);
  const [upstoxTokenInput, setUpstoxTokenInput] = useState("");
  const [localMsg, setLocalMsg] = useState<string | null>(null);
  const [showToken, setShowToken] = useState(false);

  const connected = Boolean(upstoxAuth?.token_present);

  useEffect(() => {
    writeUpstoxConnectPanelOpen(open);
  }, [open]);

  return (
    <section className={`kite-connect-panel kite-connect-panel--upstox ${open ? "is-open" : "is-collapsed"}`}>
      <button
        type="button"
        className="kite-connect-panel__header"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
      >
        <div className="kite-connect-panel__brand">
          <span className="kite-connect-panel__logo" aria-hidden="true">
            U
          </span>
          <div>
            <p className="kite-connect-panel__eyebrow">Broker connection</p>
            <h3 className="kite-connect-panel__title">Upstox</h3>
          </div>
        </div>
        <div className="kite-connect-panel__header-meta">
          <span className={`kite-connect-panel__broker-chip ${isActiveBroker ? "is-active" : "is-standby"}`}>
            {isActiveBroker ? "Active broker" : "Standby"}
          </span>
          <span className={`kite-connect-panel__status ${connected ? "is-connected" : "is-disconnected"}`}>
            <span className="kite-connect-panel__status-dot" aria-hidden="true" />
            {connected ? "Connected" : "Not connected"}
          </span>
          <ChevronIcon open={open} className="kite-connect-panel__chevron-icon" />
        </div>
      </button>

      {open ? (
        <div className="kite-connect-panel__body">
          <div className="kite-connect-panel__hero">
            <div>
              <p className="kite-connect-panel__lead">
                Paste your Upstox access token and save it here. The token is kept in the server runtime store and
                reused after restart.
              </p>
              <ul className="kite-connect-panel__facts">
                <li>Paste your Upstox access token below</li>
                <li>Saved token becomes available to the backend immediately</li>
                <li>You can refresh status after saving to confirm it is stored</li>
              </ul>
            </div>
            <div className="kite-connect-panel__actions">
              <button
                type="button"
                className="btn kite-connect-panel__connect-btn"
                onClick={async () => {
                  setLocalMsg(null);
                  await onRefreshUpstoxAuth();
                  setLocalMsg("Refreshed Upstox connection status.");
                }}
              >
                Check status
              </button>
            </div>
          </div>

          <div className="kite-connect-panel__meta-grid">
            <div className="kite-connect-panel__meta-card">
              <span className="kite-connect-panel__meta-label">Storage</span>
              <strong>{upstoxAuth?.token_source ?? "-"}</strong>
            </div>
            <div className="kite-connect-panel__meta-card">
              <span className="kite-connect-panel__meta-label">Last updated</span>
              <strong>{formatUpdatedAt(upstoxAuth?.updated_at_utc)}</strong>
            </div>
            <div className="kite-connect-panel__meta-card kite-connect-panel__meta-card--wide">
              <span className="kite-connect-panel__meta-label">API base URL</span>
              <code>{upstoxAuth?.api_base_url || "-"}</code>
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
              <ChevronIcon open={manualOpen} className="kite-connect-panel__chevron-icon kite-connect-panel__chevron-icon--small" />
            </button>
            {manualOpen ? (
              <div className="kite-connect-panel__manual-body">
                <p className="subtext">
                  Paste <code>UPSTOX_ACCESS_TOKEN</code> here. Saving replaces the previous token in the server
                  runtime store.
                </p>
                <div className="kite-connect-panel__token-row">
                  <div className="kite-connect-panel__token-input-wrap">
                    <input
                      type={showToken ? "text" : "password"}
                      value={upstoxTokenInput}
                      onChange={(e) => setUpstoxTokenInput(e.target.value)}
                      placeholder="Paste UPSTOX_ACCESS_TOKEN"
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
                    disabled={savingUpstoxToken || upstoxTokenInput.trim().length < 10}
                    onClick={async () => {
                      const ok = await onSaveUpstoxAccessToken(upstoxTokenInput.trim());
                      if (ok) {
                        setUpstoxTokenInput("");
                        setShowToken(false);
                        setLocalMsg("Upstox access token saved to the server.");
                      } else {
                        setLocalMsg("Failed to save Upstox token.");
                      }
                    }}
                  >
                    {savingUpstoxToken ? "Saving..." : "Save token"}
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          {localMsg ? (
            <p className={`kite-connect-panel__message ${connected ? "is-success" : ""}`}>{localMsg}</p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
