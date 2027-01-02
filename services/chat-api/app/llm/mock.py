"""A provider that costs nothing, for development, load tests and failure tests."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.llm.base import ChatRequest, LLMError, StreamChunk, ToolUse, Usage

# Answers in the language of the request, so that tests can see it arrive.
WORDS = {
    "uz": ["Bu", "sinov", "javobi."],
    "ru": ["Это", "тестовый", "ответ."],
    "en": ["This", "is", "a", "test", "reply."],
}

TAXI = "yandex-go__estimate_fare"


@dataclass
class MockProvider:
    first_token_seconds: float = 0.3
    token_seconds: float = 0.02
    tokens: int = 60
    # Fail after this many tokens; 0 fails before the first one.
    fail_after: int | None = None

    name: str = "mock"
    model: str = "mock-1"

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        words = WORDS[request.language]
        tokens_in = self.count_input(request)
        await asyncio.sleep(self.first_token_seconds)
        if self.wants_taxi(request):
            yield StreamChunk(tool_use=ToolUse(f"mock-{uuid.uuid4().hex}", TAXI, {"to": "Chorsu"}))
            yield StreamChunk(usage=Usage(tokens_in, 1), stop_reason="tool_use")
            return
        for i in range(self.tokens):
            if i == self.fail_after:
                raise LLMError("mock failure")
            if i > 0:
                await asyncio.sleep(self.token_seconds)
            yield StreamChunk(text=words[i % len(words)] + " ", usage=Usage(tokens_in, i + 1))
        yield StreamChunk(usage=Usage(tokens_in, self.tokens), stop_reason="end")

    @staticmethod
    def wants_taxi(request: ChatRequest) -> bool:
        """A question with "taxi" in it is answered with the help of the tool."""
        last = request.messages[-1]
        question = " ".join(str(block.get("text", "")) for block in last.content).casefold()
        return (
            request.may_use_tools
            and last.role == "user"
            and any(tool["name"] == TAXI for tool in request.tools)
            and any(word in question for word in ("taxi", "taksi", "такси"))
        )

    @staticmethod
    def count_input(request: ChatRequest) -> int:
        """About four characters per token."""
        texts = [
            request.system,
            *(str(block.get("text", "")) for m in request.messages for block in m.content),
        ]
        return sum(len(text) for text in texts) // 4
