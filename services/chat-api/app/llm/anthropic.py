"""Claude, through the Anthropic API."""

from collections.abc import AsyncIterator, Iterable, Sequence
from itertools import groupby
from typing import Any, Literal

import httpx2
from anthropic import APIConnectionError, APIStatusError, AsyncAnthropic, Timeout
from anthropic.types import Message as ClaudeMessage

from app.llm.base import ChatMessage, ChatRequest, LLMError, StreamChunk, ToolUse, Usage

# For the output of an interrupted reply: its exact number of tokens never arrives.
CHARACTERS_PER_TOKEN = 3
CACHE = {"type": "ephemeral"}
# The request itself is wrong, so another provider would not help.
# Not 400: an empty balance is also a 400.
OUR_FAULT = {413, 422}


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str, base_url: str | None = None) -> None:
        self.model = model
        self.client = AsyncAnthropic(
            api_key=api_key,
            base_url=base_url,
            # `read` is the longest silence: the API sends pings while the model thinks.
            timeout=Timeout(60, connect=5, read=30),
            max_retries=1,
        )

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        parameters: dict[str, Any] = {
            "model": self.model,
            "max_tokens": request.max_tokens,
            # One breakpoint after the tools and the system prompt, one at the end of the messages.
            "system": [{"type": "text", "text": request.system, "cache_control": CACHE}],
            "cache_control": CACHE,
            "messages": to_claude(request.messages if request.tools else without_calls(request.messages)),
            # Thinking cannot be seen and counts as output. In a chat a little is enough.
            "output_config": {"effort": "low"},
        }
        if request.tools:
            choice = "auto" if request.may_use_tools else "none"
            parameters |= {"tools": list(request.tools), "tool_choice": {"type": choice}}

        characters = 0
        try:
            # Leaving the block, also when the reply is cancelled, closes the connection
            # and so stops the model.
            async with self.client.messages.stream(**parameters) as stream:
                async for event in stream:
                    if event.type == "message_start":
                        yield StreamChunk(usage=to_usage(stream.current_message_snapshot))
                    elif event.type == "text":
                        characters += len(event.text)
                        so_far = to_usage(stream.current_message_snapshot, characters)
                        yield StreamChunk(text=event.text, usage=so_far)
                message = await stream.get_final_message()
        except APIStatusError as error:
            reason = f"{error.status_code} {error.type}: {error.message[:300]}"
            raise LLMError(reason, retryable=error.status_code not in OUR_FAULT) from error
        except (APIConnectionError, httpx2.HTTPError) as error:
            raise LLMError(f"connection: {error!r}") from error
        except ValueError as error:
            raise LLMError("tool arguments are not JSON") from error

        if message.stop_reason is None:
            raise LLMError("connection: closed before the end of the reply")
        usage = to_usage(message)
        if message.stop_reason == "refusal":
            category = message.stop_details.category if message.stop_details else None
            yield StreamChunk(usage=usage)
            raise LLMError(f"refusal: {category}", retryable=False, code="refused")
        # After any other reason the arguments may be cut off.
        if message.stop_reason == "tool_use":
            for block in message.content:
                if block.type == "tool_use":
                    yield StreamChunk(tool_use=ToolUse(block.id, block.name, dict(block.input)))
        yield StreamChunk(usage=usage, stop_reason=to_stop_reason(message), native=to_native(message))


def without_calls(messages: Sequence[ChatMessage]) -> list[ChatMessage]:
    """For a request without tools. Results of earlier calls become text next to the question.

    Claude would say nothing at all if it wanted a tool that it has used before and that is gone.
    """
    flat = []
    for message in messages:
        for block in message.content:
            if block["type"] == "tool_result":
                flat.append(ChatMessage("user", [{"type": "text", "text": block["content"]}]))
            elif block["type"] == "text":
                flat.append(ChatMessage(message.role, [block]))
    return flat


def to_claude(messages: Sequence[ChatMessage]) -> list[dict[str, Any]]:
    """Tool results belong to the user here. Neighbours of the same role are joined."""
    blocks = [(message.role, block) for message in messages for block in message.content]
    answered = {block["tool_use_id"] for _, block in blocks if block["type"] == "tool_result"}

    def allowed(block: dict[str, Any]) -> bool:
        if block["type"] == "text":
            return bool(block["text"].strip())
        # A reply that was interrupted in the middle of a tool call has no result.
        return block["type"] != "tool_use" or block["id"] in answered

    def role(item: tuple[str, dict[str, Any]]) -> str:
        return "user" if item[1]["type"] == "tool_result" or item[0] == "user" else "assistant"

    kept: Iterable[tuple[str, dict[str, Any]]] = (item for item in blocks if allowed(item[1]))
    return [{"role": key, "content": [block for _, block in group]} for key, group in groupby(kept, role)]


def to_usage(message: ClaudeMessage, characters: int = 0) -> Usage:
    usage = message.usage
    written = usage.cache_creation_input_tokens or 0
    return Usage(
        tokens_in=usage.input_tokens + written,
        tokens_out=max(usage.output_tokens, characters // CHARACTERS_PER_TOKEN),
        tokens_cached=usage.cache_read_input_tokens or 0,
        tokens_cache_write=written,
    )


def to_stop_reason(message: ClaudeMessage) -> Literal["end", "tool_use", "max_tokens"]:
    if message.stop_reason == "tool_use":
        return "tool_use"
    if message.stop_reason in ("max_tokens", "model_context_window_exceeded"):
        return "max_tokens"
    return "end"


def to_native(message: ClaudeMessage) -> list[dict[str, Any]]:
    """Claude needs its thinking back, unchanged, together with the tool results."""
    fields = {
        "thinking": ("thinking", "signature"),
        "redacted_thinking": ("data",),
        "text": ("text",),
        "tool_use": ("id", "name", "input"),
    }
    return [
        {"type": block.type, **{name: getattr(block, name) for name in fields[block.type]}}
        for block in message.content
        if block.type in fields
    ]
