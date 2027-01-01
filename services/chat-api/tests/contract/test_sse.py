"""The order and the fields of events: specs/001-chat-core/contracts/sse-events.md."""

import itertools
from typing import Any

import httpx
import pytest

from app.llm.mock import MockProvider
from tests.sse import messages, new_conversation, send


async def test_order_and_fields(client: httpx.AsyncClient) -> None:
    conversation = await new_conversation(client, "alice")
    events = await send(client, "alice", conversation, "Hello, how are you?")
    names = [name for name, _ in itertools.groupby(name for name, _ in events)]
    assert names == ["message_start", "status", "delta", "done"]
    assert [data["state"] for name, data in events if name == "status"] == ["thinking", "writing"]
    start, done = events[0][1], events[-1][1]
    assert set(start) == {"message_id", "provider", "model"}
    assert done == {"message_id": start["message_id"], "status": "complete"}


async def test_usage_is_only_for_admins(client: httpx.AsyncClient) -> None:
    conversation = await new_conversation(client, "boss")
    events = await send(client, "boss", conversation, "Hello", admin=True)
    assert [name for name, _ in events[-2:]] == ["usage", "done"]
    assert set(events[-2][1]) == {"tokens_in", "tokens_out", "tokens_cached", "cost_usd"}


@pytest.mark.parametrize("after", [0, 3])
async def test_error_replaces_done(client: httpx.AsyncClient, state: Any, after: int) -> None:
    conversation = await new_conversation(client, "alice")
    state.provider = MockProvider(0, 0, fail_after=after)
    events = await send(client, "alice", conversation, "Сколько стоит такси?")
    assert events[-1] == (
        "error",
        {
            "code": "llm_unavailable",
            "message_localized": "Помощник сейчас не может ответить. Попробуйте ещё раз.",
            "retryable": True,
        },
    )
    assert "done" not in [name for name, _ in events]
    assert [m["status"] for m in await messages(client, "alice", conversation)] == ["complete", "failed"]
    state.provider = MockProvider(0, 0, tokens=3)
    assert (await send(client, "alice", conversation, "Ещё раз"))[-1][0] == "done"
