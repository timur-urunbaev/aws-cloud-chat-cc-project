"""What a reply costs."""

from collections.abc import Sequence
from decimal import Decimal

import structlog
from api_common.models import ProviderPrice
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import Usage

log = structlog.get_logger()

MILLION = Decimal(1_000_000)


# Two rules of Anthropic that do not fit the table. Other providers report no cache writes.
CACHE_WRITE_SURCHARGE = Decimal("0.25")
# Model: above this many tokens in the prompt, everything costs so many times more.
LONG_PROMPTS = {"claude-haiku-5-5": (100_000, 5)}


def cost_usd(price: ProviderPrice, usage: Usage) -> Decimal:
    """Of one request."""
    total = (
        price.usd_per_mtok_in * (usage.tokens_in + CACHE_WRITE_SURCHARGE * usage.tokens_cache_write)
        + price.usd_per_mtok_out * usage.tokens_out
        + price.usd_per_mtok_cached * usage.tokens_cached
    )
    limit, times = LONG_PROMPTS.get(price.model, (0, 1))
    if usage.tokens_in + usage.tokens_cached > limit:
        total *= times
    return total / MILLION


async def price_usage(session: AsyncSession, provider: str, model: str, usages: Sequence[Usage]) -> Decimal:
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
    return sum((cost_usd(price, usage) for usage in usages), Decimal(0)).quantize(Decimal("0.000001"))
