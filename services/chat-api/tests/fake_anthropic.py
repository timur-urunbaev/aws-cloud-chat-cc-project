"""A server that answers like the Anthropic API, over real connections."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from app.llm.anthropic import AnthropicProvider

type Event = dict[str, Any]


def start(tokens_in: int = 100, cached: int = 0, written: int = 0) -> Event:
    usage = {
        "input_tokens": tokens_in,
        "output_tokens": 1,
        "cache_read_input_tokens": cached,
        "cache_creation_input_tokens": written,
    }
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [],
    }
    return {
        "type": "message_start",
        "message": {**message, "stop_reason": None, "stop_sequence": None, "usage": usage},
    }


def block(index: int, content: Event, *deltas: Event) -> list[Event]:
    return [
        {"type": "content_block_start", "index": index, "content_block": content},
        *({"type": "content_block_delta", "index": index, "delta": delta} for delta in deltas),
        {"type": "content_block_stop", "index": index},
    ]


def text(index: int, *pieces: str) -> list[Event]:
    return block(index, {"type": "text", "text": ""}, *({"type": "text_delta", "text": p} for p in pieces))


def thinking(index: int) -> list[Event]:
    content = {"type": "thinking", "thinking": "", "signature": ""}
    return block(index, content, {"type": "signature_delta", "signature": "signed"})


def tool_use(index: int, tool_id: str, *json_pieces: str) -> list[Event]:
    content = {"type": "tool_use", "id": tool_id, "name": "taxi_price", "input": {}}
    return block(index, content, *({"type": "input_json_delta", "partial_json": p} for p in json_pieces))


def end(reason: str = "end_turn", tokens_out: int = 20, **delta: Any) -> list[Event]:
    return [
        {
            "type": "message_delta",
            "delta": {"stop_reason": reason, "stop_sequence": None, **delta},
            "usage": {"output_tokens": tokens_out},
        },
        {"type": "message_stop"},
    ]


class FakeAnthropic:
    """Gives `replies` in order: a list of events, or a status with an error type.

    The event "hang" is silence, "drop" closes the connection.
    """

    def __init__(self, *replies: list[Event | str] | tuple[int, str]) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []
        self.headers: list[str] = []
        self.client_left = asyncio.Event()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode().lower()
            length = int(head.split("content-length: ")[1].split("\r\n")[0])
            self.headers.append(head)
            self.requests.append(json.loads(await reader.readexactly(length)))
            reply = self.replies.pop(0)
            if isinstance(reply, tuple):
                self.fail(writer, *reply)
                return
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\nconnection: close\r\n\r\n")
            for event in reply:
                if event == "drop":
                    writer.transport.abort()
                    return
                if event == "hang":
                    await reader.read()  # returns when the client leaves
                    self.client_left.set()
                    return
                assert isinstance(event, dict)
                writer.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
                await writer.drain()
        finally:
            writer.close()

    @staticmethod
    def fail(writer: asyncio.StreamWriter, status: int, error: str) -> None:
        body = json.dumps({"type": "error", "error": {"type": error, "message": "no"}}).encode()
        head = f"HTTP/1.1 {status} X\r\ncontent-type: application/json\r\ncontent-length: {len(body)}\r\n"
        writer.write(f"{head}connection: close\r\n\r\n".encode() + body)

    @asynccontextmanager
    async def provider(self) -> AsyncIterator[AnthropicProvider]:
        server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        yield AnthropicProvider("test-key", "claude-haiku-5-5", f"http://127.0.0.1:{port}")
        server.close()
