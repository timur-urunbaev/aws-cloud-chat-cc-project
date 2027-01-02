import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from api_common.models import LLMCall, Message
from sqlalchemy import select

from app.llm.base import ChatRequest, LLMError, StreamChunk, Usage
from app.llm.mock import MockProvider
from app.orchestrator import title as title_module
from app.orchestrator.title import Titles
from tests.conftest import bearer
from tests.sse import new_conversation, send


class Namer(MockProvider):
    """Answers requests for a title with `titles`, in order."""

    def __init__(self, *titles: str | Exception, seconds: float = 0) -> None:
        super().__init__(0, 0, tokens=3, name="anthropic", model="claude-haiku-5-5")
        self.titles = list(titles)
        self.seconds = seconds
        self.asked: list[str] = []

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        if not request.system.startswith("You name chats"):
            async for chunk in super().stream(request):
                yield chunk
            return
        self.asked.append(request.messages[0].content[0]["text"])
        answer = self.titles.pop(0)
        yield StreamChunk(usage=Usage(1000, 1))
        await asyncio.sleep(self.seconds)
        if isinstance(answer, Exception):
            raise answer
        yield StreamChunk(text=answer, usage=Usage(1000, 200), stop_reason="end")


@pytest.fixture
def titles(state: Any) -> Titles:
    state.titles = Titles(state.sessions)
    return state.titles


async def listed(client: httpx.AsyncClient, user: str) -> dict[str, Any]:
    page = await client.get("/api/conversations", headers=bearer(user))
    return dict(page.json()["items"][0])


async def finished(titles: Titles) -> None:
    # The reply ends for the client a moment before the title starts.
    await asyncio.sleep(0.05)
    await asyncio.gather(*titles.tasks)


async def test_named_once(client: httpx.AsyncClient, state: Any, titles: Titles) -> None:
    state.provider = namer = Namer("Taxi\nA ride to the airport")
    conversation = await new_conversation(client, "t-ann")
    await send(client, "t-ann", conversation, "Order a taxi")
    before = await listed(client, "t-ann")
    await finished(titles)
    after = await listed(client, "t-ann")
    assert (after["title"], after["summary"]) == ("Taxi", "A ride to the airport")
    assert after["updated_at"] == before["updated_at"]
    assert "Order a taxi" in namer.asked[0] and "This is a" in namer.asked[0]

    await send(client, "t-ann", conversation, "And back")
    await finished(titles)
    assert len(namer.asked) == 1
    async with state.sessions() as session:
        calls = (await session.scalars(select(LLMCall).where(LLMCall.conversation_id == conversation))).all()
        replies = await session.scalars(select(Message.tokens_out).where(Message.provider == "anthropic"))
    assert [(c.purpose, c.tokens_in, c.tokens_out, str(c.cost_usd)) for c in calls] == [
        ("title", 1000, 200, "0.000200")
    ]
    assert 200 not in replies.all()  # the cost of a reply is only its own


async def test_user_does_not_wait_and_can_name_it_first(
    client: httpx.AsyncClient, state: Any, titles: Titles
) -> None:
    state.provider = Namer("Taxi\nA ride", seconds=1)
    conversation = await new_conversation(client, "t-ben")
    async with asyncio.timeout(0.8):
        await send(client, "t-ben", conversation, "Hello")
        await client.patch(
            f"/api/conversations/{conversation}", headers=bearer("t-ben"), json={"title": "Mine"}
        )
    await finished(titles)
    named = await listed(client, "t-ben")
    assert (named["title"], named["summary"]) == ("Mine", "A ride")


@pytest.mark.parametrize("failure", [LLMError("mock failure"), RuntimeError("bug"), "", "slow"])
async def test_failure_is_tried_again(
    client: httpx.AsyncClient,
    state: Any,
    titles: Titles,
    failure: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(title_module, "TIMEOUT_SECONDS", 0.1)
    state.provider = Namer(failure, seconds=1 if failure == "slow" else 0)
    conversation = await new_conversation(client, "t-cat")
    assert (await send(client, "t-cat", conversation, "Hello"))[-1][0] == "done"
    await finished(titles)
    assert (await listed(client, "t-cat"))["title"] is None
    state.provider = Namer("Taxi\nA ride")
    await send(client, "t-cat", conversation, "Hello again")
    await finished(titles)
    assert (await listed(client, "t-cat"))["title"] == "Taxi"


async def test_no_title_without_an_answer(client: httpx.AsyncClient, state: Any, titles: Titles) -> None:
    state.provider = namer = Namer()
    namer.fail_after = 1
    conversation = await new_conversation(client, "t-dan")
    assert (await send(client, "t-dan", conversation, "Hello"))[-1][0] == "error"
    await finished(titles)
    assert namer.asked == []


async def test_stop(client: httpx.AsyncClient, state: Any, titles: Titles) -> None:
    state.provider = Namer("Taxi\nA ride", seconds=60)
    conversation = await new_conversation(client, "t-eve")
    await send(client, "t-eve", conversation, "Hello")
    await asyncio.sleep(0.05)
    assert len(titles.tasks) == 1
    async with asyncio.timeout(1):
        await titles.stop_all()
