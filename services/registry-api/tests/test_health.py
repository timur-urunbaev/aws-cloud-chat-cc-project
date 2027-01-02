import uuid
from types import SimpleNamespace

from mcp_types import Tool
from sqlalchemy import text

from tests.conftest import TAXI, effective, tool

ANYONE = uuid.uuid4()


async def policy(api: SimpleNamespace, name: str) -> tuple[str, bool]:
    async with api.state.sessions() as session:
        row = await session.execute(
            text("SELECT policy, enabled FROM mcp_tools WHERE name = :name"), {"name": f"yandex-go.{name}"}
        )
        return tuple(row.one())


async def test_tools_appear_after_the_first_check(api: SimpleNamespace) -> None:
    assert await effective(api, ANYONE) == []
    assert await api.checks.check_all()
    assert len(await effective(api, ANYONE)) == 6
    assert ("http://mcp-taxi:8080/yandex-go/mcp", "mcp-taxi") in api.mcp.asked


async def test_three_failures_hide_the_tools(api: SimpleNamespace) -> None:
    await api.checks.check_all()
    api.mcp.tools = None
    for left in (6, 6, 0):
        assert not await api.checks.check_all()
        assert len(await effective(api, ANYONE)) == left
    api.mcp.tools = TAXI
    await api.checks.check_all()
    assert len(await effective(api, ANYONE)) == 6


async def test_a_new_tool_waits_for_an_admin(api: SimpleNamespace) -> None:
    api.mcp.tools = [*TAXI, tool("rate_ride"), tool("tip_driver", reads=False)]
    await api.checks.check_all()
    assert await policy(api, "rate_ride") == ("read", False)
    assert await policy(api, "tip_driver") == ("write", False)
    assert len(await effective(api, ANYONE)) == 6


async def test_a_server_cannot_change_a_policy(api: SimpleNamespace) -> None:
    api.mcp.tools = [tool("book_ride", reads=True)]
    await api.checks.check_all()
    assert await policy(api, "book_ride") == ("write", True)


async def test_a_tool_that_is_gone_is_hidden_and_keeps_its_policy(api: SimpleNamespace) -> None:
    await api.checks.check_all()
    api.mcp.tools = TAXI[1:]
    await api.checks.check_all()
    assert "estimate_fare" not in await effective(api, ANYONE)
    api.mcp.tools = TAXI
    await api.checks.check_all()
    assert "estimate_fare" in await effective(api, ANYONE)


async def test_bad_tools_are_left_out(api: SimpleNamespace) -> None:
    api.mcp.tools = [
        *TAXI,
        tool("bad name"),
        Tool(name="list", input_schema={"type": "array"}),
        Tool(name="wrong", input_schema={"type": "object", "properties": {"a": {"type": "nonsense"}}}),
        tool("long", description="x" * 30_000),
    ]
    await api.checks.check_all()
    async with api.state.sessions() as session:
        assert await session.scalar(text("SELECT count(*) FROM mcp_tools")) == 6


async def test_each_server_is_asked_once_by_several_tasks(api: SimpleNamespace) -> None:
    api.checks.seconds = 60
    await api.checks.check_all()
    await api.checks.check_all()
    assert len(api.mcp.asked) == 1
