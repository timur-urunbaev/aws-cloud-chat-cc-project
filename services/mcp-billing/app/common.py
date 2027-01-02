"""Checks that both services make."""

from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

Amount = Annotated[int, Field(gt=0, le=1_000_000_000, description="In UZS")]


def pick[T](rows: dict[str, T], wanted: str, what: str) -> T:
    """Raises ToolError, which tells the model what there is."""
    if wanted not in rows:
        raise ToolError(f"No such {what}: {wanted[:64]!r}. Known: {', '.join(rows)}.")
    return rows[wanted]
