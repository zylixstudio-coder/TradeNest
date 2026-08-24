from app.services.regime_engine import RegimeEngine
from app.timeframe_policy import TimeframePolicy


# 4H macro with 1H + 10M confirmation.
_POLICY_4H_1H_10M = TimeframePolicy(
    use_4h_macro=True,
    use_2h_macro=False,
    use_1h_macro=False,
    use_4h=False,
    use_2h=False,
    use_1h=True,
    use_15m=False,
    use_1m=False,
    use_10m=True,
)
# 4H macro with 1H + 15m confirmation.
_POLICY_GOLD = TimeframePolicy(
    use_4h_macro=True,
    use_2h_macro=False,
    use_1h_macro=False,
    use_4h=False,
    use_2h=False,
    use_1h=True,
    use_15m=True,
    use_1m=False,
)
# 2H macro with 1H + 10m confirmation.
_POLICY_2H_MACRO = TimeframePolicy(
    use_4h_macro=False,
    use_2h_macro=True,
    use_1h_macro=False,
    use_4h=False,
    use_2h=False,
    use_1h=True,
    use_15m=False,
    use_1m=False,
    use_10m=True,
)
# 1H macro with 15m confirmation.
_POLICY_1H_MACRO = TimeframePolicy(
    use_4h_macro=False,
    use_2h_macro=False,
    use_1h_macro=True,
    use_4h=False,
    use_2h=False,
    use_1h=False,
    use_15m=True,
    use_1m=False,
)
# 1D macro with 15m confirmation.
_POLICY_1D_MACRO = TimeframePolicy(
    use_4h_macro=False,
    use_2h_macro=False,
    use_1h_macro=False,
    use_4h=False,
    use_2h=False,
    use_1h=False,
    use_15m=True,
    use_1m=False,
    use_1d_macro=True,
)


def test_regime_engine_tier_1_for_bullish_expansion():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.6,
        policy=_POLICY_4H_1H_10M,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_10m=[300, 301, 302],
    )
    assert decision.tier == "TIER_1"
    assert decision.macro_direction == "BULLISH"
    assert decision.confirmation_passed is True
    assert decision.details["macro_source"] == "4h_close_vs_prior"
    assert decision.details["base_atr_timeframe"] == "5m"
    assert decision.details["tier_atr_source"] == "5m"


def test_regime_engine_tier_3_when_no_confirmation():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.7,
        atr_10m=1.6,
        policy=_POLICY_4H_1H_10M,
        close_4h=[100, 101, 102],
        close_1h=[201, 200, 199],
        close_10m=[300, 301, 302],
    )
    assert decision.tier == "TIER_3"
    assert decision.macro_direction == "BULLISH"
    assert decision.confirmation_passed is False
    assert decision.details["1h_alignment_passed"] is False


def test_regime_engine_2h_macro_source_can_be_selected():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.6,
        policy=_POLICY_2H_MACRO,
        close_2h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_10m=[300, 301, 302],
    )
    assert decision.tier == "TIER_1"
    assert decision.macro_direction == "BULLISH"
    assert decision.confirmation_passed is True
    assert decision.details["macro_source"] == "2h_close_vs_prior"
    assert decision.details["close_2h_last"] == 102
    assert decision.details["close_2h_prev"] == 101


def test_regime_engine_1h_macro_source_can_be_selected():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=_POLICY_1H_MACRO,
        close_1h=[100, 101, 102],
        close_15m=[200, 201, 202],
    )
    assert decision.tier == "TIER_1"
    assert decision.macro_direction == "BULLISH"
    assert decision.confirmation_passed is True
    assert decision.details["macro_source"] == "1h_close_vs_prior"
    assert decision.details["close_1h_last"] == 102
    assert decision.details["close_1h_prev"] == 101


def test_regime_engine_1d_macro_source_can_be_selected():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=_POLICY_1D_MACRO,
        close_1d=[100, 101, 102],
        close_15m=[200, 201, 202],
    )
    assert decision.tier == "TIER_1"
    assert decision.macro_direction == "BULLISH"
    assert decision.confirmation_passed is True
    assert decision.details["macro_source"] == "1d_close_vs_prior"
    assert decision.details["close_1d_last"] == 102
    assert decision.details["close_1d_prev"] == 101


def test_regime_engine_1d_macro_with_4h_confirmation_is_supported():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=False,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=True,
        use_2h=False,
        use_1h=False,
        use_15m=False,
        use_1m=False,
        use_1d_macro=True,
    )
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=policy,
        close_1d=[100, 101, 102],
        close_4h=[200, 201, 202],
    )
    assert decision.tier == "TIER_1"
    assert decision.confirmation_passed is True
    assert decision.details["macro_source"] == "1d_close_vs_prior"
    assert decision.details["macro_4h"] == "BULLISH"
    assert decision.details["four_hour_alignment_passed"] is True


def test_regime_tier_tracks_live_atr_same_macro():
    engine = RegimeEngine()
    close_4h = [100, 101, 102]
    close_1h = [200, 201, 202]
    close_10m = [300, 301, 302]

    high_atr = engine.classify(
        atr_5m=1.6,
        atr_10m=1.6,
        policy=_POLICY_4H_1H_10M,
        close_4h=close_4h,
        close_1h=close_1h,
        close_10m=close_10m,
    )
    assert high_atr.tier == "TIER_1"

    lower_atr = engine.classify(
        atr_5m=0.9,
        atr_10m=0.9,
        policy=_POLICY_4H_1H_10M,
        close_4h=close_4h,
        close_1h=close_1h,
        close_10m=close_10m,
    )
    assert lower_atr.tier == "TIER_2"


def test_regime_engine_bearish_tier_with_confirmation():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=_POLICY_4H_1H_10M,
        close_4h=[100, 99, 98],
        close_1h=[200, 199, 198],
        close_10m=[300, 299, 298],
    )
    assert decision.macro_direction == "BEARISH"
    assert decision.confirmation_passed is True
    assert decision.tier == "TIER_1"


def test_regime_engine_tier_3_when_15m_disagrees_with_4h():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.7,
        atr_10m=1.7,
        policy=TimeframePolicy(
            use_4h_macro=True,
            use_2h_macro=False,
            use_1h_macro=False,
            use_4h=False,
            use_2h=False,
            use_1h=True,
            use_15m=True,
            use_1m=False,
            use_10m=False,
        ),
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_15m=[302, 301, 300],
    )
    assert decision.confirmation_passed is False
    assert decision.tier == "TIER_3"


def test_regime_engine_tier_3_when_1m_disagrees_with_4h():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.7,
        atr_10m=1.7,
        policy=TimeframePolicy(
            use_4h_macro=True,
            use_2h_macro=False,
            use_1h_macro=False,
            use_4h=False,
            use_2h=False,
            use_1h=True,
            use_15m=False,
            use_1m=True,
            use_10m=False,
        ),
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_1m=[302, 301, 300],
    )
    assert decision.confirmation_passed is False
    assert decision.tier == "TIER_3"


def test_regime_engine_gold_requires_4h_alignment():
    engine = RegimeEngine()
    decision = engine.classify(
        atr_5m=1.6,
        atr_10m=1.6,
        policy=_POLICY_GOLD,
        close_4h=[102, 101, 100],
        close_1h=[100, 101, 102],
        close_15m=[100, 101, 102],
    )
    assert decision.confirmation_passed is False
    assert decision.tier == "TIER_3"


def test_regime_engine_15m_off_skips_15m_layer():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_1m=False,
    )
    decision = engine.classify(
        atr_5m=1.6,
        atr_10m=1.6,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
    )
    assert decision.tier == "TIER_1"
    assert decision.details["fifteen_min_alignment_passed"] is True
    assert decision.details["macro_15m"] is None


def test_regime_engine_2h_alignment_is_respected():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=True,
        use_1h=True,
        use_15m=False,
        use_1m=False,
    )
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_2h=[300, 301, 302],
    )
    assert decision.tier == "TIER_1"
    assert decision.confirmation_passed is True
    assert decision.details["macro_source"] == "4h_close_vs_prior"
    assert decision.details["macro_2h"] == "BULLISH"
    assert decision.details["two_hour_alignment_passed"] is True


def test_regime_engine_2h_mismatch_blocks_confirmation():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=True,
        use_1h=True,
        use_15m=False,
        use_1m=False,
    )
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_2h=[302, 301, 300],
    )
    assert decision.tier == "TIER_3"
    assert decision.confirmation_passed is False
    assert decision.details["macro_source"] == "4h_close_vs_prior"
    assert decision.details["macro_2h"] == "BEARISH"
    assert decision.details["two_hour_alignment_passed"] is False


def test_regime_engine_10m_confirmation_is_respected():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_1m=False,
        use_10m=True,
    )
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_10m=[300, 301, 302],
    )
    assert decision.tier == "TIER_1"
    assert decision.confirmation_passed is True
    assert decision.details["macro_10m"] == "BULLISH"
    assert decision.details["ten_min_alignment_passed"] is True


def test_regime_engine_tier_uses_10m_atr_when_configured():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_1m=False,
        use_10m=False,
        base_atr_timeframe="10m",
    )
    decision = engine.classify(
        atr_5m=0.9,
        atr_10m=1.6,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
    )
    assert decision.tier == "TIER_1"
    assert decision.details["tier_atr_source"] == "10m"
    assert decision.details["atr_10m"] == 1.6
    assert decision.details["tier_reason"] == "tier_1_threshold_passed"


def test_regime_engine_marks_missing_selected_base_atr():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_1m=False,
        use_10m=False,
        base_atr_timeframe="10m",
    )
    decision = engine.classify(
        atr_5m=2.4,
        atr_10m=None,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
    )
    assert decision.tier == "TIER_3"
    assert decision.details["tier_atr_source"] == "10m_missing"
    assert decision.details["tier_atr"] is None
    assert decision.details["tier_reason"] == "base_atr_missing"


def test_regime_engine_10m_mismatch_blocks_confirmation():
    engine = RegimeEngine()
    policy = TimeframePolicy(
        use_4h_macro=True,
        use_2h_macro=False,
        use_1h_macro=False,
        use_4h=False,
        use_2h=False,
        use_1h=True,
        use_15m=False,
        use_1m=False,
        use_10m=True,
    )
    decision = engine.classify(
        atr_5m=1.5,
        atr_10m=1.5,
        policy=policy,
        close_4h=[100, 101, 102],
        close_1h=[200, 201, 202],
        close_10m=[302, 301, 300],
    )
    assert decision.tier == "TIER_3"
    assert decision.confirmation_passed is False
    assert decision.details["macro_10m"] == "BEARISH"
    assert decision.details["ten_min_alignment_passed"] is False
