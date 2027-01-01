"""What every LLM provider looks like to the rest of the service."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

type Language = Literal["uz", "ru", "en"]


@dataclass(frozen=True)
class Usage:
    """Of one request. `tokens_in` leaves out what was read from the cache, which has its own price."""

    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cached: int = 0
    # The part of `tokens_in` that was written to the cache, which costs more.
    tokens_cache_write: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.tokens_in + other.tokens_in,
            self.tokens_out + other.tokens_out,
            self.tokens_cached + other.tokens_cached,
            self.tokens_cache_write + other.tokens_cache_write,
        )

    def reported(self) -> dict[str, int]:
        """What is saved and shown."""
        return {
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "tokens_cached": self.tokens_cached,
        }


@dataclass(frozen=True)
class ToolUse:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class StreamChunk:
    """A piece of text, a complete tool call, or the end of the reply.

    `usage` is the total of the request so far: each one replaces the one before.
    """

    text: str = ""
    tool_use: ToolUse | None = None
    usage: Usage | None = None
    stop_reason: Literal["end", "tool_use", "max_tokens"] | None = None
    # With `stop_reason`: the reply in the form that this provider needs back with tool results.
    native: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant", "tool"]
    content: list[dict[str, Any]]


@dataclass(frozen=True)
class ChatRequest:
    system: str
    language: Language
    messages: Sequence[ChatMessage]
    tools: Sequence[dict[str, Any]] = field(default_factory=tuple)
    max_tokens: int = 4096


class LLMError(Exception):
    """No reply. `retryable` errors may go to the fallback provider. `code` is for the user."""

    def __init__(self, reason: str, *, retryable: bool = True, code: str = "llm_unavailable") -> None:
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable
        self.code = code


class LLMProvider(Protocol):
    name: str
    model: str

    def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        """Yields chunks. Only the last one has `stop_reason`. Raises LLMError."""
        ...
