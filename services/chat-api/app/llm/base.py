"""What every LLM provider looks like to the rest of the service."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

type Language = Literal["uz", "ru", "en"]


@dataclass(frozen=True)
class Usage:
    """`tokens_in` leaves out the cached tokens, which have their own price."""

    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cached: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.tokens_in + other.tokens_in,
            self.tokens_out + other.tokens_out,
            self.tokens_cached + other.tokens_cached,
        )


@dataclass(frozen=True)
class ToolUse:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class StreamChunk:
    """A piece of text, a complete tool call, or the end of the reply with its usage."""

    text: str = ""
    tool_use: ToolUse | None = None
    usage: Usage | None = None
    stop_reason: Literal["end", "tool_use", "max_tokens"] | None = None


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
    max_tokens: int = 1024


class LLMError(Exception):
    """The provider failed. `retryable` errors may go to the fallback provider."""

    def __init__(self, reason: str, *, retryable: bool = True) -> None:
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable


class LLMProvider(Protocol):
    name: str
    model: str

    def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        """Yields chunks. The last one has `usage` and `stop_reason`. Raises LLMError."""
        ...
