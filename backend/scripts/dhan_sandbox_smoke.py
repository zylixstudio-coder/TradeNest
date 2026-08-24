#!/usr/bin/env python3
"""Smoke-test Dhan sandbox credentials (profile + optional instrument load).

Usage (from backend/ with venv active):
  python scripts/dhan_sandbox_smoke.py

Requires in .env:
  DHAN_CLIENT_ID, DHAN_ACCESS_TOKEN, DHAN_API_BASE_URL=https://sandbox.dhan.co/v2
"""

from __future__ import annotations

import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_backend))

from app.config import Settings  # noqa: E402
from app.services.order_execution.dhan_execution import DhanExecutionService  # noqa: E402


def main() -> int:
    cfg = Settings().as_dict()
    svc = DhanExecutionService(cfg)
    if not svc.enabled():
        print("ERROR: Set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in backend/.env")
        return 1
    print(f"Base URL: {cfg.get('DHAN_API_BASE_URL')}")
    print(f"Dry run: {svc.dry_run()}")

    profile, ok = svc.fetch_profile_safe()
    if not ok:
        print("ERROR: profile request failed (check token / sandbox URL)")
        _print_dhan_403_hints(cfg.get("DHAN_API_BASE_URL", ""))
        return 2
    print("Profile OK:", profile)

    snap, pok = svc.fetch_positions_safe()
    if not pok:
        print("WARN: positions request failed")
    else:
        day = (snap or {}).get("day") or []
        print(f"Positions: {len(day)} day leg(s)")

    rows = svc.nfo_instrument_rows()
    print(f"NIFTY OPTIDX instruments loaded: {len(rows)}")
    if rows:
        print("Sample:", rows[0].get("tradingsymbol"), "security_id=", rows[0].get("security_id"))
    return 0


def _print_dhan_403_hints(base_url: str) -> None:
    """Sandbox often returns nginx HTML 403 (IP/WAF), not JSON API errors."""
    import requests

    base = str(base_url or "").rstrip("/")
    if "sandbox.dhan.co" not in base:
        print("Hint: regenerate access token; for live use web.dhan.co + static IP on this server.")
        return
    try:
        r = requests.get(f"{base}/profile", headers={"access-token": "probe"}, timeout=10)
        if r.status_code == 403 and "<html>" in (r.text or "").lower():
            print(
                "Hint: sandbox.dhan.co returned nginx 403 (blocked before API auth).\n"
                "  - Static IP on web.dhan.co applies to LIVE (api.dhan.co), not DevPortal sandbox.\n"
                "  - Try sandbox from another network, or ask Dhan to allow your server IP for sandbox.\n"
                "  - For live trading: DHAN_API_BASE_URL=https://api.dhan.co/v2 + token from web.dhan.co."
            )
    except Exception:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
