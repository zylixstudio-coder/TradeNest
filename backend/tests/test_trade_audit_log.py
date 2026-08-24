from datetime import datetime, timezone

from app.services.trade_audit_log import trade_audit_close_payload, trade_audit_open_payload


def test_open_payload_five_keys():
    p = trade_audit_open_payload(
        entry_time_utc=datetime(2026, 5, 1, 9, 15, tzinfo=timezone.utc),
        tier_at_entry="TIER_1",
        risk_budget_inr=15000.0,
        equity_mtm_inr=1_000_000.0,
    )
    assert set(p.keys()) == {
        "entry_time_utc",
        "tier_at_entry",
        "risk_budget_inr",
        "r_multiple",
        "equity_mtm_inr",
    }
    assert p["r_multiple"] is None


def test_close_payload_r():
    p = trade_audit_close_payload(
        entry_time_utc=datetime(2026, 5, 1, 9, 15, tzinfo=timezone.utc),
        tier_at_entry="TIER_2",
        risk_budget_inr=12000.0,
        r_multiple=-0.5,
        equity_mtm_inr=999_000.0,
    )
    assert p["r_multiple"] == -0.5
    assert len(p) == 5


def test_close_payload_includes_reason_when_given():
    p = trade_audit_close_payload(
        entry_time_utc=datetime(2026, 5, 1, 9, 15, tzinfo=timezone.utc),
        tier_at_entry="TIER_1",
        risk_budget_inr=12000.0,
        r_multiple=2.0,
        equity_mtm_inr=1_001_000.0,
        reason="target_2R",
    )
    assert p["reason"] == "target_2R"
    assert len(p) == 6
