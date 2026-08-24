from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_ALLOWED_PROVIDERS = {"kite", "dhan", "upstox"}


def _store_path() -> Path:
    backend_root = Path(__file__).resolve().parents[2]
    return backend_root / ".runtime" / "broker_execution_provider.json"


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


def read_runtime_broker_provider() -> dict[str, Any]:
    data = _read_runtime_file()
    provider = str(data.get("broker_execution_provider") or "").strip().lower()
    if provider not in _ALLOWED_PROVIDERS:
        return {}
    return {
        "broker_execution_provider": provider,
        "updated_at_utc": data.get("updated_at_utc"),
        "provider_source": "runtime",
    }


def write_runtime_broker_provider(provider: str) -> dict[str, Any]:
    normalized = str(provider or "").strip().lower()
    if normalized not in _ALLOWED_PROVIDERS:
        raise ValueError("broker_execution_provider must be one of: kite, dhan, upstox")

    payload = {
        "broker_execution_provider": normalized,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "provider_source": "runtime",
    }
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    return payload


def apply_runtime_broker_provider(config: dict[str, Any]) -> None:
    data = read_runtime_broker_provider()
    provider = str(data.get("broker_execution_provider") or "").strip().lower()
    if provider:
        config["BROKER_EXECUTION_PROVIDER"] = provider
