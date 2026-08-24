from app.services.order_execution.kite_execution import KiteExecutionService


class _FakeKiteClient:
    VARIETY_REGULAR = "regular"
    ORDER_TYPE_MARKET = "MARKET"
    VALIDITY_DAY = "DAY"

    def __init__(self) -> None:
        self.last_kwargs = None

    def place_order(self, **kwargs):
        self.last_kwargs = kwargs
        return "oid-123"


def test_kite_market_order_passes_market_protection(monkeypatch):
    svc = KiteExecutionService(
        {
            "KITE_API_KEY": "key",
            "KITE_ACCESS_TOKEN": "token",
            "KITE_ORDER_DRY_RUN": False,
            "KITE_MARKET_PROTECTION": 7,
        }
    )
    fake = _FakeKiteClient()
    svc._kite = fake

    result = svc.place_market_option_order(
        exchange="MCX",
        tradingsymbol="GOLDM26AUGFUT",
        transaction_type="SELL",
        quantity=1,
        product="MIS",
    )

    assert result.order_id == "oid-123"
    assert fake.last_kwargs is not None
    assert fake.last_kwargs["order_type"] == "MARKET"
    assert fake.last_kwargs["market_protection"] == 7


def test_kite_market_order_defaults_market_protection_to_auto():
    svc = KiteExecutionService(
        {
            "KITE_API_KEY": "key",
            "KITE_ACCESS_TOKEN": "token",
            "KITE_ORDER_DRY_RUN": False,
        }
    )
    fake = _FakeKiteClient()
    svc._kite = fake

    result = svc.place_market_option_order(
        exchange="MCX",
        tradingsymbol="GOLDM26AUGFUT",
        transaction_type="SELL",
        quantity=1,
        product="MIS",
    )

    assert result.order_id == "oid-123"
    assert fake.last_kwargs is not None
    assert fake.last_kwargs["market_protection"] == -1
