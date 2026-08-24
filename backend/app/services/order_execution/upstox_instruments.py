"""Upstox instruments JSON loader and tradingsymbol lookup."""

from __future__ import annotations

import gzip
import json
import logging
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)


def _parse_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, (int, float)):
        try:
            ts = float(raw)
            if ts > 10_000_000_000:
                ts /= 1000.0
            return datetime.fromtimestamp(ts, tz=timezone.utc).date()
        except (OSError, OverflowError, TypeError, ValueError):
            return None
    if isinstance(raw, str):
        if raw.isdigit():
            return _parse_date(int(raw))
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            return None
    return None


def _safe_int(raw: Any, default: int = 0) -> int:
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return default


class UpstoxInstrumentMaster:
    def __init__(
        self,
        *,
        json_url: str,
        cache_path: Path,
        cache_ttl_seconds: float = 21600,
        http_timeout: float = 30,
        segment: str = "NSE_FO",
        underlying_symbol: str = "NIFTY",
        futures_prefix: str = "",
    ) -> None:
        self._url = json_url
        self._cache_path = cache_path
        self._cache_ttl = float(cache_ttl_seconds)
        self._timeout = float(http_timeout)
        self._segment = (segment or "NSE_FO").strip().upper()
        self._underlying_symbol = (underlying_symbol or "NIFTY").strip().upper()
        self._futures_prefix = (futures_prefix or "").strip().upper()
        self._rows: list[dict[str, Any]] | None = None
        self._loaded_at: float = 0.0

    def _cache_fresh(self) -> bool:
        if not self._cache_path.exists():
            return False
        try:
            age = time.time() - self._cache_path.stat().st_mtime
            return age <= self._cache_ttl
        except Exception:
            return False

    def _download(self) -> None:
        if not self._url:
            raise RuntimeError("UPSTOX_INSTRUMENTS_JSON_URL is empty")
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(self._url, timeout=self._timeout)
        r.raise_for_status()
        self._cache_path.write_bytes(r.content)

    def _read_json_records(self) -> list[dict[str, Any]]:
        raw = self._cache_path.read_bytes()
        if self._cache_path.suffix.lower() == ".gz":
            raw = gzip.decompress(raw)
        payload = json.loads(raw.decode("utf-8"))
        data = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(data, list):
            return []
        return [row for row in data if isinstance(row, dict)]

    def _normalize_row(self, row: dict[str, Any]) -> dict[str, Any] | None:
        segment = str(row.get("segment") or "").upper()
        if segment and segment != self._segment:
            return None

        name = str(row.get("underlying_symbol") or row.get("name") or "").strip().upper()
        inst_type = str(row.get("instrument_type") or row.get("option_type") or "").strip().upper()
        ts = str(row.get("trading_symbol") or row.get("tradingsymbol") or "").strip()
        token = str(row.get("instrument_key") or row.get("instrument_token") or "").strip()
        if not ts or not token:
            return None

        if self._segment == "NSE_FO":
            if name != self._underlying_symbol:
                return None
        elif self._segment == "BSE_FO":
            if name != self._underlying_symbol:
                return None
        elif self._segment == "MCX_FO":
            ts_u = ts.upper()
            if self._futures_prefix:
                if not ts_u.startswith(self._futures_prefix):
                    return None
            elif name != self._underlying_symbol:
                return None
            if inst_type not in {"", "FUT", "FUTCOM", "FUTSTK", "FUTIDX"}:
                return None
        elif self._segment == "NSE_COM":
            if name != self._underlying_symbol:
                return None

        strike_raw = row.get("strike_price")
        if strike_raw is None:
            strike_raw = row.get("strike")
        strike: float | None = None
        if strike_raw is not None:
            try:
                strike = float(strike_raw)
            except (TypeError, ValueError):
                strike = None

        expiry = _parse_date(row.get("expiry"))
        lot_size = _safe_int(row.get("lot_size") or row.get("minimum_lot"), default=0)

        return {
            "name": name or self._underlying_symbol,
            "instrument_type": inst_type,
            "expiry": expiry,
            "strike": strike,
            "tradingsymbol": ts,
            "instrument_token": token,
            "lot_size": lot_size,
            "segment": segment,
        }

    def rows(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if (
            not force_refresh
            and self._rows is not None
            and (now - self._loaded_at) <= self._cache_ttl
        ):
            return list(self._rows)

        if force_refresh or not self._cache_fresh():
            self._download()

        rows: list[dict[str, Any]] = []
        for raw in self._read_json_records():
            norm = self._normalize_row(raw)
            if norm is not None:
                rows.append(norm)

        self._rows = rows
        self._loaded_at = now
        return list(self._rows)

    def instrument_for_tradingsymbol(self, tradingsymbol: str, *, as_of: date) -> dict[str, Any] | None:
        needle = (tradingsymbol or "").strip()
        if not needle:
            return None

        # For direct token usage, allow passing instrument key as "symbol".
        if "|" in needle:
            return {
                "tradingsymbol": needle,
                "instrument_token": needle,
                "lot_size": 0,
                "name": self._underlying_symbol,
                "instrument_type": "",
                "expiry": None,
                "strike": None,
            }

        exact = [row for row in self.rows() if str(row.get("tradingsymbol")) == needle]
        if not exact:
            upper = needle.upper()
            exact = [row for row in self.rows() if str(row.get("tradingsymbol")).upper() == upper]
        if not exact:
            return None

        # Pick nearest non-expired expiry when multiple rows share the same tradingsymbol.
        exact.sort(
            key=lambda r: (
                0 if isinstance(r.get("expiry"), date) and r["expiry"] >= as_of else 1,
                r.get("expiry") or date.max,
            )
        )
        return dict(exact[0])

    def nearest_futures_tradingsymbol(self, *, as_of: date) -> str | None:
        """Nearest non-expired futures contract for the configured segment/prefix."""
        matches: list[dict[str, Any]] = []
        rows = self._rows if self._rows is not None else self.rows()
        for row in rows:
            exp = row.get("expiry")
            if not isinstance(exp, date) or exp < as_of:
                continue
            ts = str(row.get("tradingsymbol") or "").strip()
            if not ts:
                continue
            matches.append(row)
        if not matches:
            return None
        matches.sort(key=lambda r: r.get("expiry") or date.max)
        return str(matches[0].get("tradingsymbol"))
