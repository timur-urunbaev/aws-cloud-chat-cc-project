import asyncio
import json
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from tests.conftest import alembic, bearer


async def test_healthz(client: httpx.AsyncClient) -> None:
    for path in ("/healthz", "/api/healthz"):
        assert (await client.get(path)).status_code == 200


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer x"}, {"Authorization": "Basic x"}])
async def test_unauthorized(client: httpx.AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get("/api/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_profile(client: httpx.AsyncClient) -> None:
    created = (await client.get("/api/me", headers=bearer("alice"))).json()
    assert (created["language"], created["role"], created["display_name"]) == ("uz", "user", None)
    changed = await client.patch(
        "/api/me", headers=bearer("alice"), json={"language": "ru", "display_name": " A "}
    )
    assert changed.json() == {**created, "language": "ru", "display_name": "A"}
    assert (await client.get("/api/me", headers=bearer("alice"))).json() == changed.json()
    assert (await client.get("/api/me", headers=bearer("bob"))).json()["id"] != created["id"]


@pytest.mark.parametrize("body", [{"language": "de"}, {"display_name": " "}, {"display_name": "x" * 101}])
async def test_bad_profile(client: httpx.AsyncClient, body: dict[str, str]) -> None:
    assert (await client.patch("/api/me", headers=bearer("alice"), json=body)).status_code == 422


async def test_role_follows_the_token(client: httpx.AsyncClient) -> None:
    roles = [
        (await client.get("/api/me", headers=bearer("carol", admin=admin))).json()["role"]
        for admin in (False, True, False)
    ]
    assert roles == ["user", "admin", "user"]
    await client.patch("/api/me", headers=bearer("carol"), json={"role": "admin"})
    assert (await client.get("/api/me", headers=bearer("carol"))).json()["role"] == "user"


async def test_simultaneous_first_requests(client: httpx.AsyncClient) -> None:
    responses = await asyncio.gather(*(client.get("/api/me", headers=bearer("dave")) for _ in range(10)))
    assert {r.status_code for r in responses} == {200}
    assert len({r.json()["id"] for r in responses}) == 1


async def test_request_log(client: httpx.AsyncClient, capsys: pytest.CaptureFixture[str]) -> None:
    response = await client.get("/api/me", headers=bearer("alice"))
    await client.get("/healthz")
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    # Records of the previous test may still arrive here.
    own = [r for r in records if r.get("request_id") == response.headers["x-request-id"]]
    assert [(r["event"], r["status"], r["user_id"]) for r in own] == [("request", 200, response.json()["id"])]
    assert "/healthz" not in [r.get("path") for r in records]


def test_models_match_migrations(servers: None) -> None:
    alembic("check")


def test_migration_can_be_undone(servers: None) -> None:
    alembic("downgrade", "base")
    alembic("upgrade", "head")


async def test_catalogue_of_tools(client: httpx.AsyncClient, state: Any) -> None:
    async with state.sessions() as session:
        rows = (
            await session.execute(text("SELECT name, policy, max_amount_uzs, enabled FROM mcp_tools"))
        ).all()
    policies = {row.name: row.policy for row in rows}
    assert len(policies) == 25
    # What only shows something can run without a question to the user.
    shows = ("estimate", "ride_status", "scooters", "transit", "search", "get_", "list_", "order_status")
    assert {name for name, policy in policies.items() if policy == "read"} == {
        name for name in policies if name.split(".")[1].startswith(shows)
    }
    # Money moves only up to a limit, or not at all.
    assert all(row.max_amount_uzs or not row.enabled for row in rows if row.policy == "payment")
    assert {row.name for row in rows if not row.enabled} == {
        "uzum-bank.apply_installment", "uzum-bank.change_card_limit",
    }  # fmt: skip
