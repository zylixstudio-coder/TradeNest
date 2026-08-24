"""Minimal HTTP client for DhanHQ v2 (sandbox or production)."""

from __future__ import annotations

import logging
from json import dumps
from typing import Any
from urllib.parse import urljoin

import requests

logger = logging.getLogger(__name__)


def _safe_payload_for_log(payload: Any, *, max_len: int = 1200) -> str:
    try:
        text = dumps(payload, default=str, ensure_ascii=True)
    except Exception:
        text = str(payload)
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


class DhanApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class DhanHttpClient:
    def __init__(
        self,
        *,
        base_url: str,
        access_token: str,
        client_id: str,
        timeout: float = 15.0,
    ) -> None:
        self._base = base_url.rstrip("/") + "/"
        self._access_token = access_token.strip()
        self._client_id = client_id.strip()
        self._timeout = timeout

    @property
    def client_id(self) -> str:
        return self._client_id

    def _headers(self, *, json_body: bool = True) -> dict[str, str]:
        h = {
            "access-token": self._access_token,
            "Accept": "application/json",
        }
        if self._client_id:
            h["client-id"] = self._client_id
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | list[Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = urljoin(self._base, path.lstrip("/"))
        method_u = method.upper()
        params_log = _safe_payload_for_log(params) if params else "{}"
        body_log = _safe_payload_for_log(json_body) if json_body is not None else "{}"
        logger.info(
            "🛰️ DHAN API REQUEST | %s %s | params=%s | body=%s",
            method_u,
            path,
            params_log,
            body_log,
        )
        try:
            resp = requests.request(
                method_u,
                url,
                headers=self._headers(json_body=json_body is not None),
                json=json_body,
                params=params,
                timeout=self._timeout,
            )
        except requests.Timeout as e:
            logger.error("⏱️ DHAN API TIMEOUT | %s %s", method_u, path)
            raise DhanApiError(f"Dhan API timeout: {method} {path}") from e
        except requests.RequestException as e:
            logger.error("🚫 DHAN API NETWORK ERROR | %s %s | err=%s", method_u, path, e)
            raise DhanApiError(f"Dhan API request failed: {method} {path}: {e}") from e

        if resp.status_code >= 400:
            try:
                payload = resp.json()
            except Exception:
                payload = resp.text
            detail = payload
            if isinstance(payload, str) and "<html>" in payload.lower():
                detail = "edge/WAF block (HTML 403) — sandbox may block this server IP"
            logger.error(
                "❌ DHAN API ERROR | %s %s | status=%s | payload=%s",
                method_u,
                path,
                resp.status_code,
                _safe_payload_for_log(detail),
            )
            raise DhanApiError(
                f"Dhan API {resp.status_code}: {method} {path}",
                status_code=resp.status_code,
                payload=detail,
            )

        if not resp.content:
            logger.info("✅ DHAN API OK | %s %s | status=%s | body=<empty>", method_u, path, resp.status_code)
            return None
        try:
            data = resp.json()
            logger.info(
                "✅ DHAN API OK | %s %s | status=%s | body=%s",
                method_u,
                path,
                resp.status_code,
                _safe_payload_for_log(data),
            )
            return data
        except Exception:
            text = resp.text
            logger.info(
                "✅ DHAN API OK | %s %s | status=%s | body=%s",
                method_u,
                path,
                resp.status_code,
                _safe_payload_for_log(text),
            )
            return text

    def get_profile(self) -> dict[str, Any]:
        data = self.request("GET", "profile")
        return data if isinstance(data, dict) else {}

    def get_positions(self) -> list[dict[str, Any]]:
        data = self.request("GET", "positions")
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        return []

    def place_order(self, body: dict[str, Any]) -> dict[str, Any]:
        data = self.request("POST", "orders", json_body=body)
        return data if isinstance(data, dict) else {"raw": data}

    def get_order(self, order_id: str) -> dict[str, Any]:
        data = self.request("GET", f"orders/{order_id}")
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            for row in data:
                if isinstance(row, dict):
                    return row
        return {}

    def get_trades_for_order(self, order_id: str) -> list[dict[str, Any]]:
        data = self.request("GET", f"trades/{order_id}")
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        return []
