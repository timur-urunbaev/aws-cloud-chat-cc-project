"""Settings from environment variables: specs/005-aws-platform/contracts/env.md."""

from functools import lru_cache
from typing import Literal, Self

from api_common.config import ApiSettings
from pydantic import SecretStr, model_validator


class Settings(ApiSettings):
    registry_url: str = ""
    tool_timeout_seconds: float = 5

    llm_provider: Literal["mock", "anthropic"] = "mock"
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-haiku-5-5"
    # Experiments change these to imitate a slow or a talkative model.
    mock_first_token_seconds: float = 0.3
    mock_token_seconds: float = 0.02
    mock_tokens: int = 60

    messages_per_minute: int = 20
    conversation_token_budget: int = 200_000
    heartbeat_seconds: float = 15

    @model_validator(mode="after")
    def check_llm(self) -> Self:
        if self.llm_provider == "anthropic" and not self.anthropic_api_key.get_secret_value().strip():
            raise ValueError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
