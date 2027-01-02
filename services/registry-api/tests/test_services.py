import uuid
from types import SimpleNamespace

import pytest

from tests.conftest import INTERNAL, bearer, effective, user_id


async def test_catalogue_and_search(api: SimpleNamespace) -> None:
    response = await api.client.get("/services", headers=bearer("ann"))
    assert response.json() == [
        {
            "slug": "yandex-go",
            "name": {"uz": "Yandex Go", "ru": "Yandex Go", "en": "Yandex Go"},
            "category": "transport",
            "logo_url": None,
            "accent_color": None,
            "health": "unknown",
            "user_enabled": True,
        }
    ]
    for query, count in {"yan": 1, "GO": 1, " yandex go": 1, "ndex": 0, "bank": 0}.items():
        found = await api.client.get("/services", params={"q": query}, headers=bearer("ann"))
        assert len(found.json()) == count, query
    assert (await api.client.get("/services")).status_code == 401


async def test_a_user_turns_a_service_off_only_for_themselves(api: SimpleNamespace) -> None:
    await api.checks.check_all()
    ann, ben = await user_id(api, "ann"), await user_id(api, "ben")
    assert "estimate_fare" in await effective(api, ann)
    for enabled in (False, True, False):
        url, headers = "/services/yandex-go/settings", bearer("ann")
        response = await api.client.put(url, json={"enabled": enabled}, headers=headers)
        assert (response.status_code, response.json()) == (200, {"enabled": enabled})
        assert bool(await effective(api, ann)) is enabled  # at once, although the list is cached
        assert await effective(api, ben)
        assert (await api.client.get("/services", headers=headers)).json()[0]["user_enabled"] is enabled
    await api.client.put("/services/yandex-go/settings", json={"enabled": True}, headers=bearer("ann"))


async def test_wrong_settings(api: SimpleNamespace) -> None:
    async def put(slug: str, body: dict[str, object]) -> int:
        response = await api.client.put(f"/services/{slug}/settings", json=body, headers=bearer("ann"))
        return int(response.status_code)

    assert await put("nothing", {"enabled": True}) == 404
    assert await put("yandex-go", {}) == 422
    assert await put("yandex-go", {"enabled": True, "permissions": {"book_ride": {"allowed": True}}}) == 422


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, bearer("ann")])
async def test_internal_endpoint_needs_its_own_token(api: SimpleNamespace, headers: dict[str, str]) -> None:
    response = await api.client.get(f"/internal/effective-tools/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 401


async def test_list_for_chat_api(api: SimpleNamespace) -> None:
    await api.checks.check_all()
    response = await api.client.get(f"/internal/effective-tools/{uuid.uuid4()}", headers=INTERNAL)
    tools = {tool["name"]: tool for tool in response.json()}
    assert tools["yandex-go.estimate_fare"] == {
        "name": "yandex-go.estimate_fare",
        "service": "yandex-go",
        "description": "Does estimate_fare",
        "input_schema": {"type": "object", "properties": {}},
        "policy": "read",
        "max_amount_uzs": None,
        "url": "http://mcp-taxi:8080/yandex-go/mcp",
        "auth_secret": "mcp-taxi",
    }
    assert tools["yandex-go.book_ride"]["policy"] == "write"


async def test_works_without_valkey(api: SimpleNamespace) -> None:
    from redis.asyncio import Redis  # noqa: PLC0415

    await api.checks.check_all()
    api.state.cache.valkey = Redis(host="127.0.0.1", port=1)
    assert "estimate_fare" in await effective(api, uuid.uuid4())
