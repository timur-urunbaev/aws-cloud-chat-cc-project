import time

import pytest

from app.llm.base import ChatMessage, ChatRequest, LLMError, LLMProvider
from app.llm.mock import MockProvider

REQUEST = ChatRequest("s" * 40, "ru", [ChatMessage("user", [{"type": "text", "text": "t" * 40}])])


async def test_stream() -> None:
    provider: LLMProvider = MockProvider(first_token_seconds=0, token_seconds=0, tokens=5)
    chunks = [chunk async for chunk in provider.stream(REQUEST)]
    assert all(chunk.text for chunk in chunks[:5])
    assert chunks[0].text == "Это "
    assert chunks[-1].stop_reason == "end"
    assert chunks[-1].usage is not None
    assert (chunks[-1].usage.tokens_in, chunks[-1].usage.tokens_out) == (20, 5)


@pytest.mark.parametrize("after", [0, 3])
async def test_failure(after: int) -> None:
    received = []
    with pytest.raises(LLMError) as error:
        async for chunk in MockProvider(0, 0, fail_after=after).stream(REQUEST):
            received.append(chunk)
    assert (len(received), error.value.retryable) == (after, True)


async def test_latency() -> None:
    started = time.perf_counter()
    async for _ in MockProvider(first_token_seconds=0.1, token_seconds=0).stream(REQUEST):
        break
    assert time.perf_counter() - started >= 0.1
