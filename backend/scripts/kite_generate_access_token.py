"""
Zerodha Kite Connect OAuth helper — prints access_token for KITE_ACCESS_TOKEN.

Prerequisites:
  - Kite app Redirect URL must match KITE_REDIRECT_URL exactly (default http://127.0.0.1:8765/).
  - Set in backend/.env: KITE_API_KEY, KITE_API_SECRET

Usage (from backend directory):
  python scripts/kite_generate_access_token.py

Then open the printed URL in a browser, log in to Zerodha/Kite; you will be
redirected to localhost — this script captures request_token and prints access_token.
"""

from __future__ import annotations

import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

_backend_root = Path(__file__).resolve().parent.parent
load_dotenv(_backend_root / ".env")

# Imported after dotenv so KITE_* are visible if kiteconnect reads env (it doesn't).
from kiteconnect import KiteConnect  # noqa: E402


def _parse_redirect(binding: str) -> tuple[str, int]:
    u = urlparse(binding.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"Invalid KITE_REDIRECT_URL: {binding!r}")
    port = u.port or (443 if u.scheme == "https" else 80)
    host = u.hostname
    return host, port


class OAuthCaptureHandler(BaseHTTPRequestHandler):
    state: dict[str, str | None] = {"request_token": None, "error": None}

    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        qs = parse_qs(urlparse(self.path).query)
        status = (qs.get("status") or [None])[0]
        token = (qs.get("request_token") or [None])[0]

        if status == "error":
            msg = (qs.get("message") or ["unknown_error"])[0]
            OAuthCaptureHandler.state["error"] = msg
            body = f"<html><body>Login failed: {msg}</body></html>".encode()
            code = 400
        elif token:
            # Accept whenever Zerodha sends request_token (status may be success or omitted).
            OAuthCaptureHandler.state["request_token"] = token
            body = b"<html><body>Kite login OK. You can close this tab.</body></html>"
            code = 200
        else:
            body = b"<html><body>Missing request_token. Check Redirect URL matches Kite app.</body></html>"
            code = 400

        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    import os

    api_key = os.getenv("KITE_API_KEY", "").strip()
    api_secret = os.getenv("KITE_API_SECRET", "").strip()
    redirect = os.getenv("KITE_REDIRECT_URL", "http://127.0.0.1:8765/").strip()

    missing = [n for n, v in [("KITE_API_KEY", api_key), ("KITE_API_SECRET", api_secret)] if not v]
    if missing:
        print(
            f"Missing in backend/.env: {', '.join(missing)}. "
            "(API secret is from Kite Connect app details — different from access_token.)",
            file=sys.stderr,
        )
        sys.exit(1)

    host, port = _parse_redirect(redirect)

    kite = KiteConnect(api_key=api_key)
    login_url = kite.login_url()
    print("Open this URL in your browser and complete login:\n")
    print(login_url)
    print(f"\nWaiting for redirect to {redirect!r} (timeout 10 min)...")
    print("Tip: Redirect URL in developers.kite.trade must match this EXACTLY")
    print("(including http vs https, 127.0.0.1 vs localhost, trailing slash).\n")

    OAuthCaptureHandler.state = {"request_token": None, "error": None}

    server = HTTPServer((host, port), OAuthCaptureHandler)
    server.timeout = 1.0
    deadline = time.time() + 600
    while (
        OAuthCaptureHandler.state["request_token"] is None
        and OAuthCaptureHandler.state["error"] is None
        and time.time() < deadline
    ):
        server.handle_request()

    server.server_close()

    if OAuthCaptureHandler.state["error"]:
        print(f"Error: {OAuthCaptureHandler.state['error']}", file=sys.stderr)
        sys.exit(1)

    token = OAuthCaptureHandler.state["request_token"]
    if not token:
        print(
            "\nTimed out — browser never reached this machine on that URL/port.\n"
            "Common fixes:\n"
            "  1. Kite app Redirect URL must exactly match KITE_REDIRECT_URL in .env.\n"
            "  2. Use http://127.0.0.1:8765/ (not https) unless you know TLS is set up.\n"
            "  3. Complete login + 2FA in the browser; allow Windows Firewall for Python if prompted.\n"
            "  4. If the address bar shows request_token=..., paste it below.\n",
            file=sys.stderr,
        )
        manual = input("Paste request_token only (or Enter to quit): ").strip()
        if not manual:
            sys.exit(1)
        if "request_token=" in manual:
            qraw = urlparse(manual).query if manual.startswith("http") else manual.lstrip("?")
            qs = parse_qs(qraw)
            manual = (qs.get("request_token") or [""])[0]
            if not manual:
                print("Could not parse request_token from URL.", file=sys.stderr)
                sys.exit(1)
        token = manual

    session = kite.generate_session(token, api_secret=api_secret)
    access = session.get("access_token")
    if not access:
        print(f"Unexpected session payload: {session}", file=sys.stderr)
        sys.exit(1)

    print("\n--- Paste into backend/.env ---\n")
    print(f"KITE_ACCESS_TOKEN={access}")
    print("\n(Token expires daily with Zerodha session rules — regenerate as needed.)\n")


if __name__ == "__main__":
    main()
