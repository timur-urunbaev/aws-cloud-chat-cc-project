"""Settings of chat-api and registry-api: specs/005-aws-platform/contracts/env.md."""

from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class ApiSettings(BaseSettings):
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

    # Between our own services. Locally MCP servers share one token, in AWS each has a secret
    # named MCP_TOKEN_PREFIX + mcp_servers.auth_secret.
    internal_api_token: SecretStr = SecretStr("")
    mcp_auth_token: SecretStr = SecretStr("")
    mcp_token_prefix: str = ""

    @model_validator(mode="after")
    def check_auth(self) -> Self:
        # Anyone can sign a dev token, so it must never work outside a laptop.
        if self.auth_mode == "dev" and self.environment != "local":
            raise ValueError("AUTH_MODE=dev is allowed only with ENVIRONMENT=local")
        if self.auth_mode == "cognito" and not (self.cognito_issuer and self.cognito_client_id):
            raise ValueError("AUTH_MODE=cognito needs COGNITO_ISSUER and COGNITO_CLIENT_ID")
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
