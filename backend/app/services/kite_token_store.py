from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import has_app_context

from ..extensions import db
from ..models import KiteCredential


def _store_path() -> Path:
    backend_root = Path(__file__).resolve().parents[2]
    return backend_root / ".runtime" / "kite_access_token.json"


def _read_legacy_file_token() -> dict[str, Any]:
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


def _read_db_token() -> KiteCredential | None:
    if not has_app_context():
        return None
    try:
        return db.session.query(KiteCredential).order_by(KiteCredential.id.asc()).first()
    except Exception:
        db.session.rollback()
        return None


def _migrate_legacy_file_to_db() -> KiteCredential | None:
    legacy = _read_legacy_file_token()
    token = str(legacy.get("kite_access_token") or "").strip()
    if not token or not has_app_context():
        return None
    try:
        row = _write_db_token(token)
    except Exception:
        db.session.rollback()
        return None
    try:
        path = _store_path()
        if path.is_file():
            path.unlink()
    except Exception:
        pass
    return row


def _write_db_token(access_token: str) -> KiteCredential:
    token = str(access_token or "").strip()
    now = datetime.now(timezone.utc)
    db.session.query(KiteCredential).delete()
    db.session.flush()
    row = KiteCredential(access_token=token, updated_at=now)
    db.session.add(row)
    db.session.commit()
    return row


def read_runtime_kite_token() -> dict[str, Any]:
    row = _read_db_token()
    if row is None and has_app_context():
        row = _migrate_legacy_file_to_db()
    if row is not None:
        updated = row.updated_at
        if updated is not None and updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        return {
            "kite_access_token": str(row.access_token or "").strip(),
            "updated_at_utc": updated.isoformat() if updated is not None else None,
            "token_source": "database",
        }

    legacy = _read_legacy_file_token()
    token = str(legacy.get("kite_access_token") or "").strip()
    if not token:
        return {}
    return {
        "kite_access_token": token,
        "updated_at_utc": legacy.get("updated_at_utc"),
        "token_source": "runtime",
    }


def write_runtime_kite_token(access_token: str) -> dict[str, Any]:
    token = str(access_token or "").strip()
    if not token:
        raise ValueError("access_token is required")

    if has_app_context():
        try:
            row = _write_db_token(token)
            updated = row.updated_at
            if updated is not None and updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            try:
                path = _store_path()
                if path.is_file():
                    path.unlink()
            except Exception:
                pass
            return {
                "kite_access_token": token,
                "updated_at_utc": updated.isoformat() if updated is not None else None,
                "token_source": "database",
            }
        except Exception:
            db.session.rollback()

    payload = {
        "kite_access_token": token,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "token_source": "runtime",
    }
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    return payload


def apply_runtime_kite_token(config: dict[str, Any]) -> None:
    data = read_runtime_kite_token()
    token = str(data.get("kite_access_token") or "").strip()
    if token:
        config["KITE_ACCESS_TOKEN"] = token
