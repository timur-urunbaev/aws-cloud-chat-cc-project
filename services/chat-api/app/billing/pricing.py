"""What a reply costs."""

from decimal import Decimal

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ProviderPrice
from app.llm.base import Usage

log = structlog.get_logger()

MILLION = Decimal(1_000_000)


def cost_usd(price: ProviderPrice, usage: Usage) -> Decimal:
    total = (
        price.usd_per_mtok_in * usage.tokens_in
        + price.usd_per_mtok_out * usage.tokens_out
        + price.usd_per_mtok_cached * usage.tokens_cached
    )
    return (total / MILLION).quantize(Decimal("0.000001"))


async def price_usage(session: AsyncSession, provider: str, model: str, usage: Usage) -> Decimal:
    price = await session.scalar(
        select(ProviderPrice)
        .where(
            ProviderPrice.provider == provider,
            ProviderPrice.model == model,
            ProviderPrice.valid_from <= func.current_date(),
        )
        .order_by(ProviderPrice.valid_from.desc())
        .limit(1)
    )
    if price is None:
        # The reply is more important than its price, but costs would be wrong.
        log.error("price_missing", provider=provider, model=model)
        return Decimal(0)
    return cost_usd(price, usage)
