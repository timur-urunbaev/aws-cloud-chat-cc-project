import httpx
import pytest

from tests.conftest import bearer
from tests.sse import messages, new_conversation, send


async def test_list_newest_first_in_pages(client: httpx.AsyncClient) -> None:
    created = [await new_conversation(client, "list") for _ in range(5)]
    await send(client, "list", created[0], "Hello")  # activity moves it to the top
    await client.patch(
        f"/api/conversations/{created[1]}", headers=bearer("list"), json={"title": "New"}
    )  # does not
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": "2"} | ({"cursor": cursor} if cursor else {})
        page = (await client.get("/api/conversations", headers=bearer("list"), params=params)).json()
        seen += [c["id"] for c in page["items"]]
        if not (cursor := page["next_cursor"]):
            break
    assert seen == [created[0], *created[:0:-1]]


async def test_rename_and_delete(client: httpx.AsyncClient) -> None:
    conversation = await new_conversation(client, "ren")
    url = f"/api/conversations/{conversation}"
    renamed = await client.patch(url, headers=bearer("ren"), json={"title": " Taxi "})
    assert renamed.json()["title"] == "Taxi"
    assert (await client.delete(url, headers=bearer("ren"))).status_code == 204
    assert (await client.get(url, headers=bearer("ren"))).status_code == 404
    assert (await client.get("/api/conversations", headers=bearer("ren"))).json()["items"] == []
    with pytest.raises(httpx.HTTPStatusError, match="not_found"):
        await send(client, "ren", conversation, "Hello")


async def test_other_users_see_nothing(client: httpx.AsyncClient) -> None:
    """SC-005."""
    conversation = await new_conversation(client, "owner")
    await send(client, "owner", conversation, "My secret")
    url = f"/api/conversations/{conversation}"
    for who in (bearer("thief"), bearer("thief", admin=True)):
        answers = [
            await client.get(url, headers=who),
            await client.patch(url, headers=who, json={"title": "x"}),
            await client.delete(url, headers=who),
            await client.post(f"{url}/messages", headers=who, json={"text": "x"}),
            await client.post(f"{url}/cancel", headers=who),
        ]
        assert [a.status_code for a in answers] == [404] * 5
        assert all("secret" not in a.text for a in answers)
        assert (await client.get("/api/conversations", headers=who)).json()["items"] == []
    for method, path in [
        ("GET", ""),
        ("POST", ""),
        ("GET", f"/{conversation}"),
        ("POST", f"/{conversation}/messages"),
    ]:
        assert (await client.request(method, f"/api/conversations{path}")).status_code == 401
    assert len(await messages(client, "owner", conversation)) == 2


async def test_bad_cursor(client: httpx.AsyncClient) -> None:
    for cursor in ("x", "####", "MjAyNg=="):
        response = await client.get("/api/conversations", headers=bearer("list"), params={"cursor": cursor})
        assert response.status_code == 422
