from types import SimpleNamespace
from typing import Any

from api_common.config import ApiSettings
from api_common.mcp import MCPTokens

LOCAL: dict[str, Any] = {
    "auth_mode": "dev", "db_host": "h", "db_name": "n", "db_username": "u", "db_password": "p",
    "valkey_host": "v", "mcp_auth_token": "local-token",
}  # fmt: skip


async def test_locally_there_is_one_token() -> None:
    assert await MCPTokens(ApiSettings(**LOCAL)).get("mcp-taxi") == "local-token"


async def test_in_aws_each_server_has_a_secret() -> None:
    asked: list[str] = []

    def get_secret_value(SecretId: str) -> dict[str, str]:  # noqa: N803 - of boto3
        asked.append(SecretId)
        return {"SecretString": f"token of {SecretId}"}

    settings = ApiSettings(**LOCAL, mcp_token_prefix="xop-dev/mcp/")
    tokens = MCPTokens(settings, SimpleNamespace(get_secret_value=get_secret_value))
    for _ in range(2):
        assert await tokens.get("mcp-taxi") == "token of xop-dev/mcp/mcp-taxi"
    assert asked == ["xop-dev/mcp/mcp-taxi"]  # the second time from memory
