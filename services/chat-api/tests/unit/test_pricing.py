from datetime import date
from decimal import Decimal

from app.billing.pricing import cost_usd
from app.db.models import ProviderPrice
from app.llm.base import Usage

PRICE = ProviderPrice(
    provider="p",
    model="m",
    valid_from=date(2027, 1, 1),
    usd_per_mtok_in=Decimal("0.10"),
    usd_per_mtok_out=Decimal("0.50"),
    usd_per_mtok_cached=Decimal("0.01"),
)


def test_cost() -> None:
    assert cost_usd(PRICE, Usage(1_000_000, 1_000_000, 1_000_000)) == Decimal("0.61")
    assert cost_usd(PRICE, Usage(1000, 200, 3000)) == Decimal("0.00023")
    assert cost_usd(PRICE, Usage()) == 0
