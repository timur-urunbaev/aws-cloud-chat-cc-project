"""Reads Server-Sent Events."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from tests.conftest import bearer

type Events = list[tuple[str, dict[str, Any]]]


async def new_conversation(client: httpx.AsyncClient, user: str) -> str:
    response = await client.post("/api/conversations", headers=bearer(user))
    assert response.status_code == 201
    return str(response.json()["id"])


@asynccontextmanager
async def sending(
    client: httpx.AsyncClient, user: str, conversation: str, text: str, *, admin: bool = False
) -> AsyncIterator[AsyncIterator[tuple[str, dict[str, Any]]]]:
    url = f"/api/conversations/{conversation}/messages"
    async with client.stream("POST", url, headers=bearer(user, admin=admin), json={"text": text}) as response:
        if response.status_code != 200:
            await response.aread()
            raise httpx.HTTPStatusError(response.text, request=response.request, response=response)
        assert response.headers["content-type"].startswith("text/event-stream")
        yield read(response)


async def read(response: httpx.Response) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    name = ""
    async for line in response.aiter_lines():
        if line.startswith(": "):
            yield "ping", {}
        elif line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            yield name, json.loads(line.removeprefix("data: "))


async def send(
    client: httpx.AsyncClient, user: str, conversation: str, text: str, *, admin: bool = False
) -> Events:
    async with sending(client, user, conversation, text, admin=admin) as events:
        return [event async for event in events]


async def messages(client: httpx.AsyncClient, user: str, conversation: str) -> list[dict[str, Any]]:
    response = await client.get(f"/api/conversations/{conversation}", headers=bearer(user))
    return list(response.json()["messages"])
