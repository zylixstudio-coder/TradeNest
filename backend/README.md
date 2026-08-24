# Trading Bot Backend - Milestone 1

Python + Flask backend implementing the foundation for Milestone 1:

- PostgreSQL-ready persistence for candles, regime snapshots, and system events
- Deterministic closed-candle event loop (5-minute boundary)
- Minute polling loop with 5-minute closed-candle execution gate
- Parallel per-symbol cycle processing when `SYMBOLS` contains multiple underlyings
- Multi-timeframe data sync (5m, 1h, 4h)
- ATR(14) and Ichimoku (9,26,52) calculation using closed candles
- Separate macro toggles (4H / 2H / 1H) plus lower-TF confirmation toggles
- Regime transition guard: changes only when a new selected macro close is available
- In-memory deque buffers (default 100 candles per symbol/timeframe)
- Data quality checks (gap/latency warnings in system events)
- JSON API routes for health, status, and latest regime

## Setup

1. Create a virtual environment and install dependencies:
   - `python -m venv .venv`
   - `.venv\Scripts\activate`
   - `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and update values.
3. Run migrations:
   - `flask --app run.py db init`
   - `flask --app run.py db migrate -m "initial milestone1 tables"`
   - `flask --app run.py db upgrade`
4. Start app:
   - `python run.py`

## Routes

- `GET /api/health`
- `GET /api/system/status`
- `GET /api/system/spec-vs-implementation` — JSON: documented gaps vs Version_1 / milestones (see ``app.spec_vs_implementation``)
- `GET /api/regime/latest?symbol=NIFTY`

## Notes

- **Underlying scope:** The runtime supports **`NIFTY`**, **`SENSEX`**, **`GOLD`**, and **`GOLD MINI`**. Set `SYMBOLS` to a comma-separated list such as `NIFTY,GOLD,SENSEX` to run them in parallel. `TRADING_INSTRUMENT` stays as the primary/default instrument for single-symbol routes and fallback settings.

- **Trade audit (DB):** With ``TRADE_AUDIT_MINIMAL_PAYLOAD=true`` (default), ``TRADE_POSITION_OPENED`` / ``TRADE_POSITION_CLOSED`` store only **entry time (UTC), tier, risk budget ₹, R-multiple, equity MTM ₹**. Set ``LOG_OPERATIONAL_SYSTEM_EVENTS=false`` to stop writing routine cycle events to ``system_events`` (they remain in the application log); trade rows and ``REGIME_CYCLE_SYMBOL_FAILED`` are still persisted.

- **Market data:** ``DATA_PROVIDER=kite`` only (Zerodha historical candles). Requires ``KITE_API_KEY``, ``KITE_ACCESS_TOKEN``, ``KITE_INSTRUMENT_TOKENS`` (example: ``NIFTY:256265``).
- **Order execution:** ``BROKER_EXECUTION_PROVIDER=kite``, ``dhan``, or ``upstox`` (Upstox sandbox order APIs use ``UPSTOX_ACCESS_TOKEN`` + ``UPSTOX_API_KEY``).
- If you already initialized migrations earlier, run a new migrate/upgrade after pulling these updates:
  - `flask --app run.py db migrate -m "add regime state table"`
  - `flask --app run.py db upgrade`
