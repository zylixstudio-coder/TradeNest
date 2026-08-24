from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _store_path() -> Path:
    backend_root = Path(__file__).resolve().parents[2]
    return backend_root / ".runtime" / "upstox_access_token.json"


def _read_runtime_file() -> dict[str, Any]:
    path = _store_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def read_runtime_upstox_token() -> dict[str, Any]:
    data = _read_runtime_file()
    token = str(data.get("upstox_access_token") or "").strip()
    if not token:
        return {}
    return {
        "upstox_access_token": token,
        "updated_at_utc": data.get("updated_at_utc"),
        "token_source": "runtime",
    }


def write_runtime_upstox_token(access_token: str) -> dict[str, Any]:
    token = str(access_token or "").strip()
    if not token:
        raise ValueError("access_token is required")

    payload = {
        "upstox_access_token": token,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "token_source": "runtime",
    }
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    return payload


def apply_runtime_upstox_token(config: dict[str, Any]) -> None:
    data = read_runtime_upstox_token()
    token = str(data.get("upstox_access_token") or "").strip()
    if token:
        config["UPSTOX_ACCESS_TOKEN"] = token
