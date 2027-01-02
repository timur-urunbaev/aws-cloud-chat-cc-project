import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from api_common.models import Conversation, Message
from sqlalchemy import select, text

from app.limits.ratelimit import RateLimiter
from app.llm.base import ChatRequest, StreamChunk
from app.llm.mock import MockProvider
from app.orchestrator import reply as reply_module
from tests.conftest import bearer
from tests.fake_anthropic import FakeAnthropic, end, start
from tests.fake_anthropic import text as fake_text
from tests.sse import messages, new_conversation, send, sending


class Recorder(MockProvider):
    """Remembers what it was asked."""

    def __init__(self) -> None:
        super().__init__(0, 0, tokens=3)
        self.requests: list[ChatRequest] = []

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        self.requests.append(request)
        async for chunk in super().stream(request):
            yield chunk


async def test_reply_is_saved_with_its_cost(client: httpx.AsyncClient, state: Any) -> None:
    state.provider = MockProvider(0, 0, tokens=100, name="anthropic", model="claude-haiku-5-5")
    conversation = await new_conversation(client, "ann")
    events = await send(client, "ann", conversation, "Hello there")
    shown = "".join(data["text"] for name, data in events if name == "delta")

    saved = await messages(client, "ann", conversation)
    assert [(m["role"], m["status"]) for m in saved] == [("user", "complete"), ("assistant", "complete")]
    assert saved[0]["content"] == [{"type": "text", "text": "Hello there"}]
    assert saved[1]["content"] == [{"type": "text", "text": shown}]
    assert saved[1]["id"] == events[0][1]["message_id"]

    async with state.sessions() as session:
        row = await session.scalar(select(Message).where(Message.id == saved[1]["id"]))
        total = await session.scalar(select(Conversation.tokens_total).where(Conversation.id == conversation))
    expected = (Decimal("0.10") * row.tokens_in + Decimal("0.50") * 100) / 1_000_000
    assert row.cost_usd == expected.quantize(Decimal("0.000001")) > 0
    assert (row.tokens_out, total, row.language) == (100, row.tokens_in + 100, "en")
    assert row.request_id


async def test_model_gets_the_last_20_messages(client: httpx.AsyncClient, state: Any) -> None:
    state.provider = recorder = Recorder()
    conversation = await new_conversation(client, "ben")
    for i in range(12):
        await send(client, "ben", conversation, f"question {i}")
    assert [len(r.messages) for r in recorder.requests] == [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 19, 19]
    last = recorder.requests[-1].messages
    assert [m.role for m in last] == ["user", "assistant"] * 9 + ["user"]
    assert last[-1].content[0]["text"] == "question 11"


@pytest.mark.parametrize(
    ("question", "language", "start"),
    [
        ("Salom! Toshkentda bugun ob-havo qanday?", "uz", "Bu sinov"),
        ("Закажи такси до аэропорта", "ru", "Это тестовый"),
        ("Order a taxi to the airport", "en", "This is"),
    ],
)
async def test_language(client: httpx.AsyncClient, question: str, language: str, start: str) -> None:
    conversation = await new_conversation(client, f"lang-{language}")
    events = await send(client, f"lang-{language}", conversation, question)
    assert "".join(d["text"] for n, d in events if n == "delta").startswith(start)


async def test_heartbeat(client: httpx.AsyncClient, state: Any) -> None:
    state.heartbeat_seconds = 0.1
    state.provider = MockProvider(first_token_seconds=0.55, token_seconds=0, tokens=3)
    conversation = await new_conversation(client, "cat")
    names = [name for name, _ in await send(client, "cat", conversation, "Hello")]
    assert names[:2] == ["message_start", "status"]
    assert 4 <= names.index("status", 2) - 2 <= 5
    assert names[-1] == "done"


async def test_closed_tab_stops_the_model(client: httpx.AsyncClient, state: Any) -> None:
    state.provider = MockProvider(0, 0.05, tokens=10_000)
    conversation = await new_conversation(client, "dan")
    async with sending(client, "dan", conversation, "Hello") as events:
        async for name, _ in events:
            if name == "delta":
                break
    started = time.monotonic()
    while len(saved := await messages(client, "dan", conversation)) < 2:
        assert time.monotonic() - started < 5
        await asyncio.sleep(0.1)
    assert saved[1]["status"] == "interrupted"
    assert saved[1]["content"][0]["text"]
    async with state.sessions() as session:
        row = await session.scalar(select(Message).where(Message.id == saved[1]["id"]))
    assert row.tokens_in > 0 and row.tokens_out > 0  # an interrupted reply costs money too
    assert not state.replies.replies


async def test_closed_tab_while_the_model_is_silent(client: httpx.AsyncClient, state: Any) -> None:
    state.provider = MockProvider(first_token_seconds=60)
    conversation = await new_conversation(client, "eve")
    async with sending(client, "eve", conversation, "Hello") as events:
        await anext(events)
    started = time.monotonic()
    while len(saved := await messages(client, "eve", conversation)) < 2:
        assert time.monotonic() - started < 5
        await asyncio.sleep(0.1)
    assert (saved[1]["status"], saved[1]["content"]) == ("interrupted", [])


async def test_cancel_and_parallel_message(client: httpx.AsyncClient, state: Any) -> None:
    state.provider = MockProvider(0, 0.05, tokens=10_000)
    conversation = await new_conversation(client, "fay")
    async with sending(client, "fay", conversation, "Hello") as events:
        await anext(events)
        with pytest.raises(httpx.HTTPStatusError) as error:
            await send(client, "fay", conversation, "Hello again")
        assert error.value.response.status_code == 409
        assert error.value.response.json()["code"] == "already_streaming"

        url = f"/api/conversations/{conversation}/cancel"
        assert (await client.post(url, headers=bearer("mallory"))).status_code == 404
        assert (await client.post(url, headers=bearer("fay"))).status_code == 202
        started = time.monotonic()
        rest = [event async for event in events]
        assert time.monotonic() - started < 5
    assert (rest[-1][0], rest[-1][1]["status"]) == ("done", "interrupted")

    state.provider = MockProvider(0, 0, tokens=2)
    assert (await send(client, "fay", conversation, "Hello again"))[-1][0] == "done"
    assert len(await messages(client, "fay", conversation)) == 4  # the rejected one is not saved


async def test_lock_is_renewed(
    client: httpx.AsyncClient, state: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.limits.streams.LOCK_SECONDS", 1)
    monkeypatch.setattr(reply_module, "WATCH_SECONDS", 0.3)
    state.provider = MockProvider(first_token_seconds=1.8, token_seconds=0, tokens=1)
    conversation = await new_conversation(client, "gus")
    sent = asyncio.create_task(send(client, "gus", conversation, "Hello"))
    await asyncio.sleep(1.5)
    with pytest.raises(httpx.HTTPStatusError):
        await send(client, "gus", conversation, "Hello again")
    assert (await sent)[-1][0] == "done"


async def test_rate_limit(client: httpx.AsyncClient, state: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.limits.ratelimit.time", SimpleNamespace(time=lambda: 2_000_000.0))
    state.rate_limiter = RateLimiter(state.rate_limiter.valkey, per_minute=2)
    conversation = await new_conversation(client, "hal")
    for _ in range(2):
        await send(client, "hal", conversation, "Hello")
    with pytest.raises(httpx.HTTPStatusError) as error:
        await send(client, "hal", conversation, "Hello")
    response = error.value.response
    assert (response.status_code, response.json()["message"][:6]) == (429, "Xabarl")
    assert int(response.headers["retry-after"]) > 0
    assert len(await messages(client, "hal", conversation)) == 4


async def test_stream_holds_no_database_connection(client: httpx.AsyncClient, state: Any) -> None:
    """50 streams in one task, with a pool of 7 connections."""
    state.provider = MockProvider(first_token_seconds=1, token_seconds=0, tokens=2)
    conversations = [await new_conversation(client, f"many-{i}") for i in range(50)]
    async with httpx.AsyncClient(base_url=client.base_url, timeout=20, limits=httpx.Limits()) as many:
        sent = [asyncio.create_task(send(many, f"many-{i}", c, "Hello")) for i, c in enumerate(conversations)]
        while len(state.replies.replies) < 50:
            await asyncio.sleep(0.02)
        async with state.sessions() as session:
            busy = "SELECT count(*) FROM pg_stat_activity WHERE datname = 'xop' AND state LIKE 'idle in%'"
            assert await session.scalar(text(busy)) == 0
        results = await asyncio.gather(*sent)
    assert {events[-1][0] for events in results} == {"done"}


@pytest.mark.parametrize(
    "body", [{}, {"text": "  "}, {"text": "x" * 4001}, {"text": "a", "mentioned_services": ["../x"]}]
)
async def test_bad_message(client: httpx.AsyncClient, body: dict[str, Any]) -> None:
    conversation = await new_conversation(client, "alice")
    response = await client.post(
        f"/api/conversations/{conversation}/messages", headers=bearer("alice"), json=body
    )
    assert response.status_code == 422


async def test_metrics(client: httpx.AsyncClient, capsys: pytest.CaptureFixture[str]) -> None:
    conversation = await new_conversation(client, "ivy")
    await send(client, "ivy", conversation, "Hello")
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    sets = {
        metric["Name"]: d["Dimensions"]
        for r in records
        if "_aws" in r
        for d in r["_aws"]["CloudWatchMetrics"]
        for metric in d["Metrics"]
    }
    by_provider = ["environment", "provider"]
    assert sets["CostUSD"] == [["environment"], by_provider, [*by_provider, "model"]]
    for name in ("LLMLatency", "TTFT", "TokensIn", "TokensOut", "TokensCached"):
        assert sets[name] == [by_provider]
    replies = [r for r in records if r.get("event") == "reply"]
    assert (replies[0]["conversation_id"], replies[0]["status"]) == (conversation, "complete")
    assert "Hello" not in json.dumps(records)  # what people write stays out of the logs


async def test_characters_the_database_cannot_store(client: httpx.AsyncClient) -> None:
    conversation = await new_conversation(client, "jay")
    assert (await send(client, "jay", conversation, "a\x00b"))[-1][0] == "done"
    assert (await messages(client, "jay", conversation))[0]["content"][0]["text"] == "ab"
    url = f"/api/conversations/{conversation}"
    headers = bearer("jay") | {"Content-Type": "application/json"}
    assert (await client.patch(url, headers=headers, json={"title": "a\x00b"})).json()["title"] == "ab"
    broken = await client.post(f"{url}/messages", headers=headers, content=b'{"text": "\\ud800"}')
    assert (broken.status_code, broken.json()["code"]) == (422, "invalid_request")


async def test_refused_question_is_not_sent_again(client: httpx.AsyncClient, state: Any) -> None:
    details = {"type": "refusal", "category": "cyber", "explanation": None}
    refusal = [start(), *fake_text(0, "Well"), *end("refusal", stop_details=details)]
    fake = FakeAnthropic(refusal, [start(), *fake_text(0, "Hi"), *end()])
    conversation = await new_conversation(client, "kim")
    async with fake.provider() as provider:
        state.provider = provider
        refused = (await send(client, "kim", conversation, "something bad"))[-1]
        assert (refused[0], refused[1]["code"], refused[1]["retryable"]) == ("error", "refused", False)
        assert (await send(client, "kim", conversation, "hello"))[-1][0] == "done"
    assert fake.requests[1]["messages"] == [{"role": "user", "content": [{"type": "text", "text": "hello"}]}]


async def post(client: httpx.AsyncClient, user: str, conversation: str, **body: str) -> httpx.Response:
    url = f"/api/conversations/{conversation}/messages"
    return await client.post(url, headers=bearer(user), json=body)


async def test_sending_again_repeats_only_the_reply(client: httpx.AsyncClient, state: Any) -> None:
    conversation = await new_conversation(client, "lea")
    await post(client, "lea", conversation, text="first")
    question = {"id": str(uuid.uuid4()), "text": "second"}
    state.provider = MockProvider(0, 0, fail_after=1)
    assert "event: error" in (await post(client, "lea", conversation, **question)).text

    state.provider = recorder = Recorder()
    assert "event: done" in (await post(client, "lea", conversation, **question)).text
    saved = await messages(client, "lea", conversation)
    assert [(m["role"], m["status"]) for m in saved] == [
        ("user", "complete"), ("assistant", "complete"),
        ("user", "complete"), ("assistant", "failed"), ("assistant", "complete"),
    ]  # fmt: skip
    assert saved[2]["id"] == question["id"]

    await post(client, "lea", conversation, text="third")
    asked = [
        [(m.role, m.content[0]["text"]) for m in r.messages if m.role == "user"] for r in recorder.requests
    ]
    assert asked == [
        [("user", "first"), ("user", "second")],
        [("user", "first"), ("user", "second"), ("user", "third")],
    ]
    roles = [[m.role for m in r.messages] for r in recorder.requests]
    assert roles == [["user", "assistant", "user"], ["user", "assistant"] * 2 + ["user"]]


async def test_only_the_last_own_message_can_be_sent_again(client: httpx.AsyncClient) -> None:
    conversation, other = await new_conversation(client, "max"), await new_conversation(client, "max")
    old, new = {"id": str(uuid.uuid4()), "text": "a"}, {"id": str(uuid.uuid4()), "text": "b"}
    for question in (old, new):
        assert (await post(client, "max", conversation, **question)).status_code == 200
    reply = (await messages(client, "max", conversation))[-1]["id"]
    for where, body in [
        (conversation, old),
        (conversation, {**new, "text": "changed"}),
        (conversation, {"id": reply, "text": "b"}),
        (other, new),
        (conversation, {"id": "x", "text": "b"}),
    ]:
        refused = await post(client, "max", where, **body)
        assert (refused.status_code, refused.json()["code"]) == (422, "invalid_request")
    foreign = await new_conversation(client, "nina")
    assert (await post(client, "nina", foreign, **new)).status_code == 422
    # The refusals have left no lock behind.
    assert (await post(client, "max", conversation, **new)).status_code == 200
