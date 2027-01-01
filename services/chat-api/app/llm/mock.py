"""A provider that costs nothing, for development, load tests and failure tests."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.llm.base import ChatRequest, LLMError, StreamChunk, Usage

# Answers in the language of the request, so that tests can see it arrive.
WORDS = {
    "uz": ["Bu", "sinov", "javobi."],
    "ru": ["Это", "тестовый", "ответ."],
    "en": ["This", "is", "a", "test", "reply."],
}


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
        for i in range(self.tokens):
            if i == self.fail_after:
                raise LLMError("mock failure")
            if i > 0:
                await asyncio.sleep(self.token_seconds)
            yield StreamChunk(text=words[i % len(words)] + " ", usage=Usage(tokens_in, i + 1))
        yield StreamChunk(usage=Usage(tokens_in, self.tokens), stop_reason="end")

    @staticmethod
    def count_input(request: ChatRequest) -> int:
        """About four characters per token."""
        texts = [
            request.system,
            *(str(block.get("text", "")) for m in request.messages for block in m.content),
        ]
        return sum(len(text) for text in texts) // 4
