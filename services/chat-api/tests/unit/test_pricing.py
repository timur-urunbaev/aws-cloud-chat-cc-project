from datetime import date
from decimal import Decimal

from api_common.models import ProviderPrice

from app.billing.pricing import cost_usd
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


def test_rules_of_haiku() -> None:
    haiku = ProviderPrice(
        provider="anthropic",
        model="claude-haiku-5-5",
        valid_from=date(2027, 1, 1),
        usd_per_mtok_in=Decimal("0.10"),
        usd_per_mtok_out=Decimal("0.50"),
        usd_per_mtok_cached=Decimal("0.01"),
    )
    # 2000 at the normal price and 8000 at 1.25 of it.
    assert cost_usd(haiku, Usage(10_000, tokens_cache_write=8000)) == Decimal("0.0012")
    assert cost_usd(haiku, Usage(40_000, 1000, 60_000)) == Decimal("0.0051")
    assert cost_usd(haiku, Usage(40_001, 1000, 60_000)) == 5 * Decimal("0.0051001")
