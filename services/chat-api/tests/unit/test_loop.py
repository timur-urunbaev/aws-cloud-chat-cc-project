from collections.abc import AsyncIterator

import pytest

from app.llm.base import ChatMessage, ChatRequest, LLMError, StreamChunk, ToolUse, Usage
from app.orchestrator.loop import MAX_STEPS, Turn, run

REQUEST = ChatRequest(
    "system", "en", [ChatMessage("user", [{"type": "text", "text": "hi"}])], tools=[{"name": "t"}]
)


class Scripted:
    name = model = "scripted"

    def __init__(self, *chunks: StreamChunk, wants_tools: bool = False) -> None:
        self.chunks = chunks
        self.wants_tools = wants_tools
        self.requests: list[ChatRequest] = []

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        self.requests.append(request)
        if self.wants_tools and request.may_use_tools:
            yield StreamChunk(tool_use=ToolUse(f"c{len(self.requests)}", "t", {}))
            yield StreamChunk(usage=Usage(1, 1), stop_reason="tool_use")
            return
        for chunk in self.chunks:
            yield chunk


async def run_tools(calls: list[ToolUse]) -> list[dict[str, object]]:
    return [{"type": "tool_result", "tool_use_id": call.id, "content": "42"} for call in calls]


@pytest.mark.parametrize("chunks", [[], [StreamChunk(text="cut off")], [StreamChunk(stop_reason="end")]])
async def test_empty_or_truncated_reply_is_a_failure(chunks: list[StreamChunk]) -> None:
    with pytest.raises(LLMError):
        async for _ in run(Scripted(*chunks), REQUEST, Turn()):
            pass


async def test_steps_are_limited_and_the_last_one_answers() -> None:
    provider = Scripted(StreamChunk(text="ok", usage=Usage(1, 1), stop_reason="end"), wants_tools=True)
    turn = Turn()
    async for _ in run(provider, REQUEST, turn, run_tools):
        pass
    assert len(provider.requests) == MAX_STEPS
    assert [r.may_use_tools for r in provider.requests] == [True] * (MAX_STEPS - 1) + [False]
    assert all(r.tools for r in provider.requests)
    assert turn.content[-1] == {"type": "text", "text": "ok"}
    assert turn.usage == Usage(MAX_STEPS, MAX_STEPS)
    roles = [m.role for m in provider.requests[-1].messages]
    assert roles == ["user"] + ["assistant", "tool"] * (MAX_STEPS - 1)


@pytest.mark.parametrize("empty_steps", [1, 2])
async def test_an_empty_reply_gets_one_reminder(empty_steps: int) -> None:
    class Silent(Scripted):
        async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
            self.requests.append(request)
            if len(self.requests) > empty_steps:
                yield StreamChunk(text="ok")
            yield StreamChunk(usage=Usage(1, 1), stop_reason="end")

    provider, turn, failed = Silent(), Turn(), False
    try:
        async for _ in run(provider, REQUEST, turn, run_tools):
            pass
    except LLMError:
        failed = True
    assert failed is (empty_steps == 2)
    assert [len(r.tools) for r in provider.requests] == [1, 0]
    assert provider.requests[1].system.startswith("system\n")
    assert turn.usage == Usage(2, 2)
