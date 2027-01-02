"""Metrics of what the models used."""

from decimal import Decimal

from app.llm.base import LLMProvider, Usage
from app.telemetry.metrics import emit


async def report_usage(provider: LLMProvider, usage: Usage, cost: Decimal) -> None:
    by_provider = {"provider": provider.name}
    tokens: dict[str, tuple[float, str]] = {
        "TokensIn": (usage.tokens_in, "Count"),
        "TokensOut": (usage.tokens_out, "Count"),
        "TokensCached": (usage.tokens_cached, "Count"),
    }
    await emit(tokens, by_provider)
    await emit({"CostUSD": (float(cost), "None")}, {}, by_provider, {**by_provider, "model": provider.model})
