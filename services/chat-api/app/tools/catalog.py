"""Which tools the model may use in this reply."""

import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import structlog
from api_common.models import Policy

log = structlog.get_logger()

TIMEOUT_SECONDS = 2
# Our names have a dot, which model providers do not accept.
SEPARATOR = "__"


@dataclass(frozen=True)
class Tool:
    name: str  # yandex-go.estimate_fare
    service: str
    description: str
    input_schema: dict[str, Any]
    policy: Policy
    url: str
    auth_secret: str | None

    @property
    def short_name(self) -> str:
        """As its server calls it."""
        return self.name.removeprefix(f"{self.service}.")

    @property
    def model_name(self) -> str:
        return f"{self.service}{SEPARATOR}{self.short_name}"

    def definition(self) -> dict[str, Any]:
        """For the model. Without the address and the policy: they are not its business."""
        return {
            "name": self.model_name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolCatalog:
    def __init__(self, http: httpx.AsyncClient, registry_url: str, token: str) -> None:
        self.http = http
        self.registry_url = registry_url
        self.token = token

    async def load(self, user_id: uuid.UUID) -> list[Tool]:
        """Empty without the registry: the chat itself must go on."""
        if not self.registry_url:
            return []
        try:
            response = await self.http.get(
                f"{self.registry_url}/internal/effective-tools/{user_id}",
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            tools = [
                Tool(**{name: row[name] for name in Tool.__dataclass_fields__}) for row in response.json()
            ]
        except (httpx.HTTPError, ValueError, KeyError) as error:
            log.warning("tools_unavailable", error=repr(error)[:300])
            return []
        # Orders and payments need a confirmation by the user, which comes with 003.
        return [tool for tool in tools if tool.policy == "read"]
