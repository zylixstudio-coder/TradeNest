"""
Print recent stored candles from Postgres (same data as the debug HTTP endpoint).

Usage (from repo root or backend):
  cd backend
  set ENABLE_LOOP=false
  python scripts/inspect_recent_candles.py --symbol NIFTY --timeframe 4h --limit 26

  # Same as above if SYMBOLS in .env is NIFTY,... or omit --symbol (defaults to first SYMBOLS entry or NIFTY).

Requires DATABASE_URL and populated `candles` table.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_backend))
os.chdir(_backend)

os.environ.setdefault("ENABLE_LOOP", "false")

from dotenv import load_dotenv

load_dotenv(_backend / ".env")

from app import create_app  # noqa: E402
from app.services.debug_candles import recent_candles_summary  # noqa: E402


def _default_symbol() -> str:
    raw = os.getenv("SYMBOLS", "NIFTY")
    first = raw.split(",")[0].strip()
    return first or "NIFTY"


def main() -> None:
    p = argparse.ArgumentParser(description="Dump recent OHLC bars from DB.")
    p.add_argument(
        "--symbol",
        default=_default_symbol(),
        help="Stored symbol key (default: first SYMBOLS from .env, else NIFTY).",
    )
    p.add_argument("--timeframe", default="4h", choices=["5m", "1h", "4h"])
    p.add_argument("--limit", type=int, default=26)
    args = p.parse_args()

    app = create_app(debug=False)
    with app.app_context():
        payload, err = recent_candles_summary(args.symbol, args.timeframe, args.limit)
        if err:
            msg, code = err
            print(msg, file=sys.stderr)
            sys.exit(code if code < 256 else 1)
        print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
