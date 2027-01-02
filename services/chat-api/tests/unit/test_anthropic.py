import asyncio
from typing import Any

import pytest

from app.config import Settings
from app.llm.anthropic import to_claude, without_calls
from app.llm.base import ChatMessage, ChatRequest, LLMError, StreamChunk, ToolUse, Usage
from app.orchestrator.loop import Turn, run
from tests.fake_anthropic import FakeAnthropic, end, start, text, thinking, tool_use

TOOL = {"name": "taxi_price", "description": "d", "input_schema": {"type": "object"}}
RESULT = {"type": "tool_result", "tool_use_id": "t1", "content": "25000"}


def words(value: str) -> dict[str, Any]:
    return {"type": "text", "text": value}


def call(tool_id: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": tool_id, "name": "taxi_price", "input": {"to": "Chorsu"}}


def ask(**changes: Any) -> ChatRequest:
    return ChatRequest("system", "en", [ChatMessage("user", [words("hi")])], **changes)


async def collect(fake: FakeAnthropic, request: ChatRequest | None = None) -> list[StreamChunk]:
    async with fake.provider() as provider:
        return [chunk async for chunk in provider.stream(request or ask())]


async def test_text_and_usage() -> None:
    fake = FakeAnthropic([start(100, cached=50, written=30), *thinking(0), *text(1, "Sa", "lom"), *end()])
    chunks = await collect(fake)
    assert [c.text for c in chunks if c.text] == ["Sa", "lom"]
    assert chunks[-1].usage == Usage(tokens_in=130, tokens_out=20, tokens_cached=50, tokens_cache_write=30)
    assert [c.stop_reason for c in chunks if c.stop_reason] == ["end"]


async def test_request() -> None:
    fake = FakeAnthropic([start(), *text(0, "ok"), *end()])
    await collect(fake)
    sent = fake.requests[0]
    assert sent["model"] == "claude-haiku-5-5"
    assert sent["stream"] is True
    assert sent["system"] == [{"type": "text", "text": "system", "cache_control": {"type": "ephemeral"}}]
    assert sent["messages"] == [{"role": "user", "content": [words("hi")]}]
    # Haiku 5.5 refuses these.
    assert not {"temperature", "top_p", "top_k", "fallbacks", "tools"} & set(sent)
    assert "test-key" in fake.headers[0]


async def test_tools_get_the_thinking_back() -> None:
    first = [
        start(),
        *thinking(0),
        *text(1, "Let me look."),
        *tool_use(2, "t1", '{"to": ', '"Chorsu"}'),
        *end("tool_use"),
    ]
    fake = FakeAnthropic(first, [start(300), *text(0, "25 000"), *end()])
    calls: list[ToolUse] = []

    async def run_tools(wanted: list[ToolUse]) -> list[dict[str, Any]]:
        calls.extend(wanted)
        return [RESULT]

    turn = Turn()
    async with fake.provider() as provider:
        async for _ in run(provider, ask(tools=[TOOL]), turn, run_tools):
            pass
    assert calls == [ToolUse("t1", "taxi_price", {"to": "Chorsu"})]
    assert fake.requests[1]["messages"][1:] == [
        {
            "role": "assistant",
            "content": [
                {"type": "thinking", "thinking": "", "signature": "signed"},
                words("Let me look."),
                call("t1"),
            ],
        },
        {"role": "user", "content": [RESULT]},
    ]
    assert turn.content == [words("Let me look."), call("t1"), RESULT, words("25 000")]
    assert turn.usages == [Usage(100, 20), Usage(300, 20)]


async def test_cut_off_tool_call_is_not_run() -> None:
    chunks = await collect(
        FakeAnthropic([start(), *text(0, "x"), *tool_use(1, "t1", '{"to": "Cho'), *end("max_tokens")])
    )
    assert not [c for c in chunks if c.tool_use]
    assert chunks[-1].stop_reason == "max_tokens"


@pytest.mark.parametrize(
    ("replies", "retryable", "reason"),
    [
        ([(529, "overloaded_error")] * 2, True, "529 overloaded_error"),
        ([(429, "rate_limit_error")] * 2, True, "429 rate_limit_error"),
        ([(401, "authentication_error")], True, "401 authentication_error"),
        ([(400, "invalid_request_error")], True, "400 invalid_request_error"),
        ([(413, "request_too_large")], False, "413 request_too_large"),
        ([[start(), *text(0, "a")[:2], "drop"]], True, "connection"),
        (
            [[start(), {"type": "error", "error": {"type": "overloaded_error", "message": "no"}}]],
            True,
            "overloaded_error",
        ),
        ([[start(), *tool_use(0, "t1", "{nonsense")]], True, "not JSON"),
        (
            [
                [
                    start(),
                    *end(
                        "refusal", stop_details={"type": "refusal", "category": "cyber", "explanation": None}
                    ),
                ]
            ],
            False,
            "refusal: cyber",
        ),
    ],
)
async def test_failures(replies: list[Any], retryable: bool, reason: str) -> None:
    with pytest.raises(LLMError, match=reason) as error:
        await collect(FakeAnthropic(*replies))
    assert error.value.retryable is retryable
    assert error.value.code == ("refused" if "refusal" in reason else "llm_unavailable")


async def test_one_retry() -> None:
    fake = FakeAnthropic((529, "overloaded_error"), [start(), *text(0, "ok"), *end()])
    assert [c.text for c in await collect(fake) if c.text] == ["ok"]


async def test_cancel_stops_claude_and_keeps_an_estimate() -> None:
    fake = FakeAnthropic([start(100), *text(0, "a" * 300)[:2], "hang"])
    turn = Turn()

    async def reply() -> None:
        async with fake.provider() as provider:
            async for _ in run(provider, ask(), turn):
                pass

    task = asyncio.create_task(reply())
    while not turn.content:
        await asyncio.sleep(0.01)
    task.cancel()
    await asyncio.wait_for(fake.client_left.wait(), 2)
    assert turn.usage == Usage(100, 100)


def test_history() -> None:
    history = [
        ChatMessage("user", [words("one")]),
        ChatMessage("user", [words("two")]),
        # A saved reply holds the calls, the results and the text of all its steps.
        ChatMessage("assistant", [words("Looking."), call("t1"), RESULT, words("25 000")]),
        ChatMessage("user", [words("three")]),
        ChatMessage("assistant", [words(" "), call("unanswered")]),
        ChatMessage("user", [words("four")]),
    ]
    assert to_claude(history) == [
        {"role": "user", "content": [words("one"), words("two")]},
        {"role": "assistant", "content": [words("Looking."), call("t1")]},
        {"role": "user", "content": [RESULT]},
        {"role": "assistant", "content": [words("25 000")]},
        {"role": "user", "content": [words("three"), words("four")]},
    ]


def test_history_without_tools() -> None:
    history = [
        ChatMessage("user", [words("one")]),
        ChatMessage("assistant", [words("Looking."), call("t1"), RESULT, words("25 000")]),
        ChatMessage("user", [words("two")]),
        # A step that is not finished: the thinking belongs to the call and goes with it.
        ChatMessage("assistant", [{"type": "thinking", "thinking": "", "signature": "s"}, call("t2")]),
        ChatMessage("tool", [RESULT]),
    ]
    assert to_claude(without_calls(history)) == [
        {"role": "user", "content": [words("one")]},
        {"role": "assistant", "content": [words("Looking.")]},
        {"role": "user", "content": [words(RESULT["content"])]},
        {"role": "assistant", "content": [words("25 000")]},
        {"role": "user", "content": [words("two"), words(RESULT["content"])]},
    ]


def test_key_is_required() -> None:
    settings: dict[str, Any] = {
        "auth_mode": "dev",
        "db_host": "h",
        "db_name": "n",
        "db_username": "u",
        "db_password": "p",
        "valkey_host": "v",
    }
    settings["db_password"] = "hunter2"
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY") as error:
        Settings(**settings, llm_provider="anthropic", anthropic_api_key=" \n")
    assert "hunter2" not in str(error.value)
