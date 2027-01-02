import json
import uuid
from typing import Any

import httpx
import pytest

from app.tools.catalog import ToolCatalog

ROW: dict[str, Any] = {
    "name": "yandex-go.estimate_fare", "service": "yandex-go", "description": "Price",
    "input_schema": {"type": "object"}, "policy": "read", "max_amount_uzs": None,
    "url": "http://mcp-taxi:8080/yandex-go/mcp", "auth_secret": "mcp-taxi",
}  # fmt: skip
USER = uuid.uuid4()


async def load(answer: httpx.Response | Exception) -> list[Any]:
    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == f"http://registry/internal/effective-tools/{USER}"
        assert request.headers["authorization"] == "Bearer internal"
        if isinstance(answer, Exception):
            raise answer
        return answer

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
        return await ToolCatalog(http, "http://registry", "internal").load(USER)


async def test_the_model_sees_neither_addresses_nor_orders() -> None:
    order = ROW | {"name": "yandex-go.book_ride", "policy": "write"}
    payment = ROW | {"name": "yandex-go.pay", "policy": "payment"}
    tools = await load(httpx.Response(200, json=[ROW, order, payment]))
    assert [tool.definition() for tool in tools] == [
        {"name": "yandex-go__estimate_fare", "description": "Price", "input_schema": {"type": "object"}}
    ]
    assert tools[0].short_name == "estimate_fare"


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("no"),
        httpx.ReadTimeout("slow"),
        httpx.Response(500),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, text=json.dumps([{"name": "x"}])),
    ],
)
async def test_without_the_registry_there_are_no_tools(answer: httpx.Response | Exception) -> None:
    assert await load(answer) == []
