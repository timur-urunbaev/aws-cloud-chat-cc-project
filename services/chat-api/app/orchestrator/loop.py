"""Asks the model, runs the tools it wants and asks again."""

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

from app.llm.base import LAST_ANSWER, ChatMessage, ChatRequest, LLMError, LLMProvider, ToolUse, Usage

MAX_STEPS = 6  # FR-014

type Event = tuple[str, dict[str, Any]]
# Returns one tool_result block for each call.
type RunTools = Callable[[list[ToolUse]], Awaitable[list[dict[str, Any]]]]


@dataclass
class Turn:
    """What the reply has produced so far, also when it is interrupted."""

    content: list[dict[str, Any]] = field(default_factory=list)
    # One for each request: the price depends on the size of a single prompt.
    usages: list[Usage] = field(default_factory=list)
    first_token_seconds: float | None = None

    @property
    def usage(self) -> Usage:
        return sum(self.usages, Usage())

    def add_text(self, text: str) -> None:
        if self.content and self.content[-1]["type"] == "text":
            self.content[-1]["text"] += text
        else:
            self.content.append({"type": "text", "text": text})


async def run(
    provider: LLMProvider, request: ChatRequest, turn: Turn, run_tools: RunTools | None = None
) -> AsyncIterator[Event]:
    """Yields SSE events and fills `turn`. Raises LLMError if the provider fails."""
    started = time.perf_counter()
    reminded = not request.tools  # then the prompt says so already
    for step in range(1, MAX_STEPS + 2):
        if step >= MAX_STEPS:
            request = replace(request, may_use_tools=False)
        yield "status", {"state": "thinking"}

        tool_uses: list[ToolUse] = []
        before = len(turn.content)
        stop_reason = None
        writing = False
        native = None
        turn.usages.append(Usage())
        async for chunk in provider.stream(request):
            if turn.first_token_seconds is None and (chunk.text or chunk.tool_use):
                turn.first_token_seconds = time.perf_counter() - started
            if chunk.text:
                if not writing:
                    writing = True
                    yield "status", {"state": "writing"}
                turn.add_text(chunk.text)
                yield "delta", {"text": chunk.text}
            if chunk.tool_use:
                tool_uses.append(chunk.tool_use)
            if chunk.usage:
                turn.usages[-1] = chunk.usage
            stop_reason = chunk.stop_reason or stop_reason
            native = chunk.native or native

        if stop_reason == "end" and not (writing or tool_uses or reminded):
            reminded = True
            system = f"{request.system}\n{LAST_ANSWER[request.language]}"
            request = replace(request, system=system, tools=())
            continue
        if stop_reason is None or not (writing or tool_uses):
            raise LLMError("empty or truncated reply")
        if not tool_uses or run_tools is None:
            return

        calls = [{"type": "tool_use", "id": t.id, "name": t.name, "input": t.arguments} for t in tool_uses]
        turn.content.extend(calls)
        answer = native or turn.content[before:]
        results = await run_tools(tool_uses)
        turn.content.extend(results)
        request = replace(
            request,
            messages=[*request.messages, ChatMessage("assistant", answer), ChatMessage("tool", results)],
        )
