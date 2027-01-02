from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from api_common.models import LLMCall, Message
from sqlalchemy import update

from app.llm.mock import MockProvider
from tests.conftest import bearer
from tests.sse import messages, new_conversation, send

URL = "/api/admin/usage"


async def test_budget(client: httpx.AsyncClient, state: Any) -> None:
    state.token_budget = 50
    state.provider = MockProvider(0, 0, tokens=100)
    conversation = await new_conversation(client, "b-ann")
    assert (await send(client, "b-ann", conversation, "Hello"))[-1][0] == "done"
    with pytest.raises(httpx.HTTPStatusError) as error:
        await send(client, "b-ann", conversation, "Hello again")
    response = error.value.response
    assert (response.status_code, response.json()) == (
        429,
        {"code": "budget_exceeded", "message": "Bu suhbat limitga yetdi. Yangi suhbat boshlang."},
    )
    assert "retry-after" not in response.headers  # waiting does not help
    assert len(await messages(client, "b-ann", conversation)) == 2
    another = await new_conversation(client, "b-ann")
    assert (await send(client, "b-ann", another, "Hello"))[-1][0] == "done"


async def test_only_admins(client: httpx.AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401
    refused = await client.get(URL, headers=bearer("u-bob"))
    assert (refused.status_code, refused.json()["code"]) == (403, "forbidden")


async def test_totals_by_day_and_model(client: httpx.AsyncClient, state: Any) -> None:
    conversation = await new_conversation(client, "u-cat")
    ids = []
    for model in ("m-1", "m-1", "m-2"):
        state.provider = MockProvider(0, 0, tokens=10, name="p", model=model)
        ids.append((await send(client, "u-cat", conversation, "Hello"))[0][1]["message_id"])
    numbers = {"tokens_in": 7, "tokens_out": 3, "tokens_cached": 2, "cost_usd": Decimal("0.000150")}
    # The edges of two days in UTC.
    times = [datetime(2020, 5, 1, tzinfo=UTC), datetime(2020, 5, 1, 23, 59, 59, tzinfo=UTC)]
    times.append(datetime(2020, 5, 2, tzinfo=UTC))
    async with state.sessions() as session:
        for message_id, created_at in zip(ids, times, strict=True):
            await session.execute(
                update(Message).where(Message.id == message_id).values(created_at=created_at, **numbers)
            )
        title = LLMCall(conversation_id=conversation, purpose="title", provider="p", model="m-1", **numbers)
        title.created_at = times[1]
        session.add(title)
        await session.commit()

    async def usage(first: str, last: str) -> dict[str, Any]:
        params = {"from": first, "to": last}
        response = await client.get(URL, headers=bearer("u-boss", admin=True), params=params)
        assert response.status_code == 200
        return dict(response.json())

    both = await usage("2020-05-01", "2020-05-02")
    one = {
        "day": "2020-05-01",
        "provider": "p",
        "model": "m-1",
        "replies": 2,
        "tokens_in": 21,
        "tokens_out": 9,
    }
    two = {
        "day": "2020-05-02",
        "provider": "p",
        "model": "m-2",
        "replies": 1,
        "tokens_in": 7,
        "tokens_out": 3,
    }
    one |= {"tokens_cached": 6, "cost_usd": 0.00045}
    two |= {"tokens_cached": 2, "cost_usd": 0.00015}
    assert both["items"] == [one, two]
    assert both["total"] == {
        "replies": 3,
        "tokens_in": 28,
        "tokens_out": 12,
        "tokens_cached": 8,
        "cost_usd": 0.0006,
    }
    assert (await usage("2020-05-02", "2020-05-02"))["items"] == [two]
    empty = await usage("2020-05-03", "2020-05-03")
    assert (empty["items"], empty["total"]["replies"], empty["total"]["cost_usd"]) == ([], 0, 0)


async def test_default_period(client: httpx.AsyncClient) -> None:
    conversation = await new_conversation(client, "u-dan")
    await send(client, "u-dan", conversation, "Hello")
    report = (await client.get(URL, headers=bearer("u-boss", admin=True))).json()
    first, last = date.fromisoformat(report["first_day"]), date.fromisoformat(report["last_day"])
    assert last - first == timedelta(days=29)
    assert report["items"][-1]["replies"] > 0


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2020-05-02", "to": "2020-05-01"},
        {"from": "2020-01-01", "to": "2021-01-01"},
        {"to": "0001-01-01"},
        {"to": "9999-12-31"},
        {"from": "yesterday"},
    ],
)
async def test_bad_period(client: httpx.AsyncClient, params: dict[str, str]) -> None:
    response = await client.get(URL, headers=bearer("u-boss", admin=True), params=params)
    assert (response.status_code, response.json()["code"]) == (422, "invalid_request")
