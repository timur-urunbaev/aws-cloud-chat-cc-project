"""Runs the tools the model asks for."""

import asyncio
import hashlib
import json
import time
import uuid
from collections.abc import Callable, Sequence
from typing import Any

import structlog
from api_common.mcp import MCPClient, result_text
from api_common.metrics import emit
from api_common.models import ToolCall, uuid7
from jsonschema import Draft202012Validator

from app.llm.base import ToolUse
from app.tools.catalog import SEPARATOR, Tool

log = structlog.get_logger()

MAX_RESULT_CHARACTERS = 32_000
MAX_SUMMARY_CHARACTERS = 500


def hash_arguments(arguments: dict[str, Any]) -> str:
    canonical = json.dumps(arguments, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def as_data(service: str, text: str) -> str:
    """Marks text from outside, which must not be able to close the mark itself."""
    safe = text.replace("</tool_result", "<\\/tool_result")
    return f'<tool_result source="{service}" trust="untrusted">{safe}</tool_result>'


class ToolError(Exception):
    """`reason` is for the log and the table, the message is for the model."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class ToolRunner:
    """The tools of one reply. `calls` are saved together with it."""

    def __init__(
        self,
        tools: Sequence[Tool],
        mcp: MCPClient,
        send: Callable[[tuple[str, dict[str, Any]]], None],
        *,
        user_id: uuid.UUID,
        message_id: uuid.UUID,
    ) -> None:
        self.tools = {tool.model_name: tool for tool in tools}
        self.mcp = mcp
        self.send = send
        self.user_id = user_id
        self.message_id = message_id
        self.calls: list[ToolCall] = []

    async def run(self, uses: list[ToolUse]) -> list[dict[str, Any]]:
        """Returns one tool_result block for each call, in the same order."""
        return list(await asyncio.gather(*(self.run_one(use) for use in uses)))

    async def run_one(self, use: ToolUse) -> dict[str, Any]:
        tool = self.tools.get(use.name)
        if tool is None:
            log.warning("unknown_tool", tool=use.name[:100])
            return self.block(use, use.name.partition(SEPARATOR)[0], "There is no such tool.", ok=False)

        call_id = uuid7()
        # Stays so if the reply is stopped in the middle of the call.
        call = ToolCall(
            id=call_id,
            message_id=self.message_id,
            user_id=self.user_id,
            tool_name=tool.name,
            policy=tool.policy,
            args=use.arguments,
            args_hash=hash_arguments(use.arguments),
            status="failed",
            error="cancelled",
            idempotency_key=str(call_id),
        )
        self.calls.append(call)
        names = {"service": tool.service, "tool": tool.short_name}
        self.send(("status", {"state": "calling_tool", **names}))
        self.send(
            (
                "tool_call",
                {"tool_call_id": str(call_id), **names, "policy": tool.policy, "args_preview": use.arguments},
            )
        )
        started = time.perf_counter()
        try:
            text = await self.execute(tool, use.arguments)
            call.status, call.error, ok = "executed", None, True
        except ToolError as error:
            text, call.error, ok = str(error), error.reason, False
            if error.reason == "needs_confirmation":
                call.status = "blocked"
        milliseconds = (time.perf_counter() - started) * 1000
        call.latency_ms = round(milliseconds)
        summary = text[:MAX_SUMMARY_CHARACTERS]
        call.result_summary = {"text": summary}
        self.send(("tool_result", {"tool_call_id": str(call_id), "ok": ok, "summary": summary}))
        log.info("tool_call", ok=ok, error=call.error, ms=call.latency_ms, **names)
        await emit(
            {"ToolLatency": (milliseconds, "Milliseconds"), "ToolErrors": (0 if ok else 1, "Count")},
            {"service": tool.service},
            names,
        )
        return self.block(use, tool.service, text, ok=ok)

    async def execute(self, tool: Tool, arguments: dict[str, Any]) -> str:
        """Raises ToolError."""
        # Also here, whatever the model was offered.
        if tool.policy != "read":
            raise ToolError("needs_confirmation", "Not done: this action needs a confirmation by the user.")
        problems = sorted(
            f"{error.json_path}: {error.message}"
            for error in Draft202012Validator(tool.input_schema).iter_errors(arguments)
        )
        if problems:
            raise ToolError("schema_invalid", f"Wrong arguments. {'; '.join(problems)[:500]}")
        try:
            result = await self.mcp.call_tool(tool.url, tool.auth_secret, tool.short_name, arguments)
        except TimeoutError as error:
            raise ToolError(
                "timeout", "The service did not answer in time. Tell the user it is unavailable now."
            ) from error
        except Exception as error:
            log.warning("mcp_failed", service=tool.service, error=repr(error)[:300])
            raise ToolError("unavailable", "The service is unavailable now. Tell the user.") from error
        text = result_text(result)
        if len(text) > MAX_RESULT_CHARACTERS:
            log.warning("tool_result_cut", service=tool.service, characters=len(text))
            text = text[:MAX_RESULT_CHARACTERS] + " [cut]"
        if result.is_error:
            raise ToolError("tool_error", text or "The service reported an error.")
        return text

    @staticmethod
    def block(use: ToolUse, service: str, text: str, *, ok: bool) -> dict[str, Any]:
        return {
            "type": "tool_result",
            "tool_use_id": use.id,
            "content": as_data(service, text),
            "is_error": not ok,
        }
