"""Timeframe policy defaults and env overrides."""

from __future__ import annotations

import os

from app.timeframe_policy import (
    TimeframePolicy,
    resolve_timeframe_policy,
)


def test_nifty_defaults_without_env_overrides(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.delenv("V1_USE_4H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_2H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_1H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_1D_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_2H", raising=False)
    monkeypatch.delenv("V1_USE_1H", raising=False)
    monkeypatch.delenv("V1_USE_15M", raising=False)
    monkeypatch.delenv("V1_USE_10M", raising=False)
    monkeypatch.delenv("V1_USE_1M", raising=False)
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "NIFTY", "SYMBOLS": "NIFTY"})
    assert policy == TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=True,
        use_2h=False,
        use_1h=True,
        use_15m=True,
        use_10m=False,
        use_1m=False,
    )
    assert policy.macro_timeframe() == "4h"


def test_gold_defaults_without_env_overrides(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.delenv("V1_USE_4H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_2H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_1H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_1D_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_2H", raising=False)
    monkeypatch.delenv("V1_USE_1H", raising=False)
    monkeypatch.delenv("V1_USE_15M", raising=False)
    monkeypatch.delenv("V1_USE_10M", raising=False)
    monkeypatch.delenv("V1_USE_1M", raising=False)
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "GOLD", "SYMBOLS": "GOLD"})
    assert policy == TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=True,
        use_2h=False,
        use_1h=True,
        use_15m=True,
        use_10m=False,
        use_1m=False,
    )
    assert policy.macro_timeframe() == "4h"


def test_gold_mini_defaults_without_env_overrides(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.delenv("V1_USE_4H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_2H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_1H_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_1D_MACRO", raising=False)
    monkeypatch.delenv("V1_USE_2H", raising=False)
    monkeypatch.delenv("V1_USE_1H", raising=False)
    monkeypatch.delenv("V1_USE_15M", raising=False)
    monkeypatch.delenv("V1_USE_10M", raising=False)
    monkeypatch.delenv("V1_USE_1M", raising=False)
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "GOLD MINI", "SYMBOLS": "GOLD MINI"})
    assert policy == TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=True,
        use_2h=False,
        use_1h=True,
        use_15m=True,
        use_10m=False,
        use_1m=False,
    )
    assert policy.macro_timeframe() == "4h"


def test_env_overrides_profile_defaults(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.setenv("V1_USE_4H_MACRO", "false")
    monkeypatch.setenv("V1_USE_2H_MACRO", "true")
    monkeypatch.setenv("V1_USE_1H_MACRO", "false")
    monkeypatch.delenv("V1_USE_1D_MACRO", raising=False)
    monkeypatch.setenv("V1_USE_2H", "true")
    monkeypatch.setenv("V1_USE_1H", "false")
    monkeypatch.setenv("V1_USE_10M", "true")
    monkeypatch.setenv("V1_USE_1M", "true")
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "NIFTY", "SYMBOLS": "NIFTY"})
    assert policy.use_4h_macro is False
    assert policy.use_2h_macro is True
    assert policy.macro_timeframe() == "2h"
    assert policy.use_10m is True
    assert policy.use_1m is True


def test_v1_use_4h_false_can_select_1h_macro(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.setenv("V1_USE_4H_MACRO", "false")
    monkeypatch.delenv("V1_USE_2H_MACRO", raising=False)
    monkeypatch.setenv("V1_USE_2H", "false")
    monkeypatch.setenv("V1_USE_1H_MACRO", "true")
    monkeypatch.delenv("V1_USE_1D_MACRO", raising=False)
    monkeypatch.setenv("V1_USE_1H", "true")
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "NIFTY", "SYMBOLS": "NIFTY"})
    assert policy.use_4h_macro is False
    assert policy.use_2h_macro is False
    assert policy.use_1h_macro is True
    assert policy.use_2h is False
    assert policy.use_1h is True
    assert policy.has_macro_source() is True
    assert policy.macro_timeframe() == "1h"


def test_strict_regime_bar_uses_selected_macro(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.setenv("V1_USE_4H_MACRO", "false")
    monkeypatch.setenv("V1_USE_2H_MACRO", "true")
    monkeypatch.setenv("V1_USE_1H_MACRO", "true")
    monkeypatch.delenv("V1_USE_1D_MACRO", raising=False)
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "NIFTY", "SYMBOLS": "NIFTY"})
    assert policy.strict_regime_bar_timeframe({"V1_STRICT_4H_REGIME_STEP": True}) == "2h"


def test_v1_use_1d_macro_can_select_1d_macro(monkeypatch):
    monkeypatch.delenv("V1_USE_4H", raising=False)
    monkeypatch.setenv("V1_USE_4H_MACRO", "false")
    monkeypatch.delenv("V1_USE_2H_MACRO", raising=False)
    monkeypatch.setenv("V1_USE_1H_MACRO", "false")
    monkeypatch.setenv("V1_USE_1D_MACRO", "true")
    policy = resolve_timeframe_policy({"TRADING_INSTRUMENT": "NIFTY", "SYMBOLS": "NIFTY"})
    assert policy.use_4h_macro is False
    assert policy.use_2h_macro is False
    assert policy.use_1h_macro is False
    assert policy.use_1d_macro is True
    assert policy.macro_timeframe() == "1d"


def test_use_15m_false_disables_entry_alignment():
    policy = TimeframePolicy(
        use_4h_macro=False,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_10m=False,
        use_1m=False,
    )
    assert policy.entry_15m_alignment_enabled({"V1_REQUIRE_15M_ALIGNMENT": True}) is False


def test_use_2h_is_included_in_sync_and_regime_lists():
    policy = TimeframePolicy(
        use_4h_macro=False,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=True,
        use_1h=True,
        use_15m=False,
        use_1m=False,
    )
    assert "2h" in policy.regime_timeframes()
    assert "2h" in policy.sync_timeframes()


def test_use_10m_is_included_in_sync_and_regime_lists():
    policy = TimeframePolicy(
        use_4h_macro=False,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_1m=False,
        use_10m=True,
    )
    assert "10m" in policy.regime_timeframes()
    assert "10m" in policy.sync_timeframes()


def test_sync_timeframes_skip_disabled():
    policy = TimeframePolicy(
        use_4h_macro=False,
        use_2h_macro=False,
        use_1h_macro=True,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=True,
        use_10m=False,
        use_1m=False,
    )
    assert "4h" not in policy.sync_timeframes()
    assert "15m" in policy.sync_timeframes()
    assert "5m" in policy.sync_timeframes()
