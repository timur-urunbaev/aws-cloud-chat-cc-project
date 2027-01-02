"""Brings the saved tools of a server in line with what it offers."""

import json
import re

import structlog
from api_common.models import MCPServer, MCPTool, Service
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from mcp_types import Tool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()

NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
MAX_SCHEMA_CHARACTERS = 20_000
MAX_DESCRIPTION = 2000


def problem(tool: Tool) -> str | None:
    """Why a tool cannot be used."""
    if not NAME.fullmatch(tool.name):
        return "name"
    if tool.input_schema.get("type") != "object":
        return "schema is not an object"
    if len(json.dumps(tool.input_schema)) > MAX_SCHEMA_CHARACTERS:
        return "schema is too long"
    try:
        Draft202012Validator.check_schema(tool.input_schema)
    except SchemaError as error:
        return f"schema: {error.message[:200]}"
    return None


async def sync_tools(session: AsyncSession, server: MCPServer, offered: list[Tool]) -> bool:
    """Returns whether anything changed. Policies of known tools stay. New tools wait for an admin."""
    service = await session.scalar(select(Service).where(Service.mcp_server_id == server.id))
    if service is None:
        return False
    saved = {
        tool.name: tool
        for tool in await session.scalars(select(MCPTool).where(MCPTool.server_id == server.id))
    }
    usable = {}
    for tool in offered:
        if reason := problem(tool):
            log.warning("tool_rejected", server=server.name, tool=tool.name[:64], reason=reason)
        else:
            usable[f"{service.slug}.{tool.name}"] = tool

    changed = False
    for name, tool in usable.items():
        annotations = tool.annotations.model_dump(exclude_none=True) if tool.annotations else {}
        row = saved.get(name)
        if row is None:
            # A hint of the server is only a suggestion for the admin.
            policy = "read" if annotations.get("read_only_hint") else "write"
            row = MCPTool(
                server_id=server.id, service_slug=service.slug, name=name, policy=policy, enabled=False
            )
            session.add(row)
        description = (tool.description or "")[:MAX_DESCRIPTION]
        new = (description, tool.input_schema, annotations)
        if (row.description, row.input_schema, row.annotations) != new:
            row.description, row.input_schema, row.annotations = new
            changed = True
    for name, row in saved.items():
        if name not in usable and row.input_schema is not None:
            row.input_schema = None
            changed = True
    return changed
