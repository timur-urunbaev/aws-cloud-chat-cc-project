"""Chooses the provider."""

from app.config import Settings
from app.llm.anthropic import AnthropicProvider
from app.llm.base import LLMProvider
from app.llm.mock import MockProvider


def create_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockProvider(
            first_token_seconds=settings.mock_first_token_seconds,
            token_seconds=settings.mock_token_seconds,
            tokens=settings.mock_tokens,
        )
    return AnthropicProvider(settings.anthropic_api_key.get_secret_value().strip(), settings.anthropic_model)
