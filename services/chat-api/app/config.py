"""Settings from environment variables: specs/005-aws-platform/contracts/env.md."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    # Errors would print the values, secrets too.
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    environment: str = "local"
    port: int = 8000

    auth_mode: Literal["cognito", "dev"] = "cognito"
    cognito_issuer: str = ""
    cognito_client_id: str = ""

    db_host: str
    db_port: int = 5432
    db_name: str
    db_username: str
    db_password: SecretStr
    # RDS accepts only TLS. The image contains its CA certificates.
    db_tls: bool = True
    db_ca_file: str = "/etc/ssl/certs/rds-global-bundle.pem"

    valkey_host: str
    valkey_port: int = 6379
    valkey_tls: bool = True
    valkey_cluster: bool = True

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
    def check_auth(self) -> Self:
        # Anyone can sign a dev token, so it must never work outside a laptop.
        if self.auth_mode == "dev" and self.environment != "local":
            raise ValueError("AUTH_MODE=dev is allowed only with ENVIRONMENT=local")
        if self.auth_mode == "cognito" and not (self.cognito_issuer and self.cognito_client_id):
            raise ValueError("AUTH_MODE=cognito needs COGNITO_ISSUER and COGNITO_CLIENT_ID")
        return self

    @model_validator(mode="after")
    def check_llm(self) -> Self:
        if self.llm_provider == "anthropic" and not self.anthropic_api_key.get_secret_value().strip():
            raise ValueError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
        return self

    @property
    def db_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_username,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
