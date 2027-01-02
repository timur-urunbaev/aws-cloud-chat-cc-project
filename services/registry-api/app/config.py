"""Settings from environment variables: specs/005-aws-platform/contracts/env.md."""

from functools import lru_cache
from typing import Self

from api_common.config import ApiSettings
from pydantic import model_validator


class Settings(ApiSettings):
    health_check_seconds: float = 60

    @model_validator(mode="after")
    def check_internal_token(self) -> Self:
        if not self.internal_api_token.get_secret_value():
            raise ValueError("INTERNAL_API_TOKEN is empty")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
