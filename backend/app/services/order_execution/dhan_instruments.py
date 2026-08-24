"""Dhan scrip master → normalized NFO rows (Kite-compatible fields + security_id)."""

from __future__ import annotations

import csv
import io
import logging
import time
from datetime import date
from pathlib import Path
from typing import Any

import requests

from .strike_resolver import parse_kite_expiry

logger = logging.getLogger(__name__)


def _float_or_none(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def normalize_dhan_csv_row(row: dict[str, str]) -> dict[str, Any] | None:
    """Map one Dhan detailed scrip row to internal instrument dict."""
    exch_id = (row.get("EXCH_ID") or "").strip().upper()
    segment = (row.get("SEGMENT") or "").strip().upper()
    if exch_id not in ("NSE", "BSE", "MCX"):
        return None
    if segment not in ("D", "M"):
        return None
    underlying = (row.get("UNDERLYING_SYMBOL") or "").strip().upper()
    inst_type = (row.get("INSTRUMENT") or "").upper()
    if exch_id == "MCX":
        if inst_type not in ("FUTCOM", "OPTFUT"):
            return None
    elif underlying not in ("NIFTY", "SENSEX"):
        return None
    elif inst_type not in ("OPTIDX", "FUTIDX"):
        return None
    expiry = parse_kite_expiry(row.get("SM_EXPIRY_DATE"))
    sec = (row.get("SECURITY_ID") or "").strip()
    sym = (row.get("SYMBOL_NAME") or "").strip()
    if not sec or not sym or expiry is None:
        return None
    if inst_type in ("FUTIDX", "FUTCOM"):
        return {
            "name": underlying,
            "instrument_type": "FUT",
            "expiry": expiry,
            "strike": None,
            "tradingsymbol": sym,
            "security_id": sec,
            "lot_size": int(float(row.get("LOT_SIZE") or 0) or 0),
            "exchange_segment": f"{exch_id}_FNO",
        }
    opt = (row.get("OPTION_TYPE") or "").upper()
    if opt not in ("CE", "PE"):
        return None
    strike = _float_or_none(row.get("STRIKE_PRICE"))
    if strike is None:
        return None
    return {
        "name": underlying,
        "instrument_type": opt,
        "expiry": expiry,
        "strike": strike,
        "tradingsymbol": sym,
        "security_id": sec,
        "lot_size": int(float(row.get("LOT_SIZE") or 0) or 0),
        "exchange_segment": f"{exch_id}_FNO",
    }


def load_nifty_nfo_rows_from_csv_text(text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    out: list[dict[str, Any]] = []
    for row in reader:
        if not row:
            continue
        norm = normalize_dhan_csv_row(row)
        if norm:
            out.append(norm)
    return out


def download_instruments_csv(url: str, *, timeout: float = 60.0) -> str:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.text


class DhanInstrumentMaster:
    def __init__(
        self,
        *,
        csv_url: str,
        cache_path: Path,
        cache_ttl_seconds: float,
        http_timeout: float = 60.0,
        exchange_id: str = "NSE",
        underlying_symbol: str = "NIFTY",
    ) -> None:
        self._csv_url = csv_url
        self._cache_path = cache_path
        self._cache_ttl = cache_ttl_seconds
        self._http_timeout = http_timeout
        self._exchange_id = (exchange_id or "NSE").strip().upper()
        self._underlying_symbol = (underlying_symbol or "NIFTY").strip().upper()
        self._rows: list[dict[str, Any]] | None = None
        self._loaded_at: float = 0.0

    def rows(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if (
            not force_refresh
            and self._rows is not None
            and (now - self._loaded_at) <= self._cache_ttl
        ):
            return list(self._rows)

        text = self._load_csv_text(force_refresh=force_refresh)
        parsed = load_nifty_nfo_rows_from_csv_text(text)
        if self._exchange_id != "NSE" or self._underlying_symbol != "NIFTY":
            parsed = [
                row
                for row in parsed
                if str(row.get("name") or "").strip().upper() == self._underlying_symbol
                and str((row.get("exchange_segment") or "").split("_", 1)[0]).strip().upper() == self._exchange_id
            ]
        self._rows = parsed
        self._loaded_at = now
        logger.info("Dhan instrument master: %s F&O rows loaded", len(parsed))
        return list(parsed)

    def instrument_for_tradingsymbol(
        self,
        tradingsymbol: str,
        *,
        as_of: date | None = None,
    ) -> dict[str, Any] | None:
        """Resolve scrip row; disambiguate duplicate SYMBOL_NAME by expiry."""
        sym = (tradingsymbol or "").strip()
        if not sym:
            return None
        rows = self.rows()
        matches = [r for r in rows if str(r.get("tradingsymbol")) == sym]
        if not matches:
            return None
        if len(matches) == 1:
            return matches[0]
        ref = as_of or date.today()
        on_day = [r for r in matches if r.get("expiry") == ref]
        if on_day:
            return on_day[0]
        future = sorted(
            (r for r in matches if r.get("expiry") and r["expiry"] >= ref),
            key=lambda r: r["expiry"],
        )
        if future:
            return future[0]
        past = sorted(
            (r for r in matches if r.get("expiry") and r["expiry"] < ref),
            key=lambda r: r["expiry"],
            reverse=True,
        )
        return past[0] if past else matches[0]

    def security_id_for_tradingsymbol(
        self,
        tradingsymbol: str,
        *,
        as_of: date | None = None,
    ) -> str | None:
        row = self.instrument_for_tradingsymbol(tradingsymbol, as_of=as_of)
        if not row:
            return None
        return str(row.get("security_id") or "") or None

    def _load_csv_text(self, *, force_refresh: bool) -> str:
        path = self._cache_path
        if (
            not force_refresh
            and path.is_file()
            and (time.time() - path.stat().st_mtime) <= self._cache_ttl
        ):
            return path.read_text(encoding="utf-8", errors="replace")

        try:
            text = download_instruments_csv(self._csv_url, timeout=self._http_timeout)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return text
        except Exception:
            if path.is_file():
                logger.warning("Dhan CSV download failed; using cached file %s", path)
                return path.read_text(encoding="utf-8", errors="replace")
            raise
