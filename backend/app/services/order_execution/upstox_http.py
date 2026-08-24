"""Minimal HTTP client for Upstox v2/v3 trading APIs."""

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


class UpstoxApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class UpstoxHttpClient:
    def __init__(
        self,
        *,
        base_url: str,
        hft_base_url: str,
        access_token: str,
        timeout: float = 15.0,
        algo_name: str = "",
    ) -> None:
        self._base = base_url.rstrip("/") + "/"
        self._hft_base = hft_base_url.rstrip("/") + "/"
        self._access_token = access_token.strip()
        self._timeout = timeout
        self._algo_name = algo_name.strip()

    def _headers(self, *, json_body: bool = True) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self._access_token}",
            "Accept": "application/json",
        }
        if json_body:
            h["Content-Type"] = "application/json"
        if self._algo_name:
            h["X-Algo-Name"] = self._algo_name
        return h

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | list[Any] | None = None,
        params: dict[str, Any] | None = None,
        hft: bool = False,
    ) -> Any:
        base = self._hft_base if hft else self._base
        url = urljoin(base, path.lstrip("/"))
        method_u = method.upper()
        params_log = _safe_payload_for_log(params) if params else "{}"
        body_log = _safe_payload_for_log(json_body) if json_body is not None else "{}"
        logger.info(
            "UPSTOX API REQUEST | %s %s | params=%s | body=%s",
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
            logger.error("UPSTOX API TIMEOUT | %s %s", method_u, path)
            raise UpstoxApiError(f"Upstox API timeout: {method_u} {path}") from e
        except requests.RequestException as e:
            logger.error("UPSTOX API NETWORK ERROR | %s %s | err=%s", method_u, path, e)
            raise UpstoxApiError(f"Upstox API request failed: {method_u} {path}: {e}") from e

        if resp.status_code >= 400:
            try:
                payload = resp.json()
            except Exception:
                payload = resp.text
            logger.error(
                "UPSTOX API ERROR | %s %s | status=%s | payload=%s",
                method_u,
                path,
                resp.status_code,
                _safe_payload_for_log(payload),
            )
            raise UpstoxApiError(
                f"Upstox API {resp.status_code}: {method_u} {path}",
                status_code=resp.status_code,
                payload=payload,
            )

        if not resp.content:
            logger.info("UPSTOX API OK | %s %s | status=%s | body=<empty>", method_u, path, resp.status_code)
            return None
        try:
            data = resp.json()
            logger.info(
                "UPSTOX API OK | %s %s | status=%s | body=%s",
                method_u,
                path,
                resp.status_code,
                _safe_payload_for_log(data),
            )
            return data
        except Exception:
            text = resp.text
            logger.info(
                "UPSTOX API OK | %s %s | status=%s | body=%s",
                method_u,
                path,
                resp.status_code,
                _safe_payload_for_log(text),
            )
            return text

    @staticmethod
    def _unwrap_data(payload: Any) -> Any:
        if isinstance(payload, dict) and "data" in payload:
            return payload.get("data")
        return payload

    def get_profile(self) -> dict[str, Any]:
        data = self._unwrap_data(self.request("GET", "user/profile"))
        return data if isinstance(data, dict) else {}

    def get_positions(self) -> list[dict[str, Any]]:
        data = self._unwrap_data(self.request("GET", "portfolio/short-term-positions"))
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        return []

    def place_order_v3(self, body: dict[str, Any]) -> dict[str, Any]:
        data = self.request("POST", "order/place", json_body=body, hft=True)
        return data if isinstance(data, dict) else {"raw": data}

    def get_order_details(self, order_id: str) -> dict[str, Any]:
        data = self._unwrap_data(self.request("GET", "order/details", params={"order_id": order_id}))
        return data if isinstance(data, dict) else {}

    def get_order_trades(self, order_id: str) -> list[dict[str, Any]]:
        data = self._unwrap_data(self.request("GET", "order/trades", params={"order_id": order_id}))
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        return []
