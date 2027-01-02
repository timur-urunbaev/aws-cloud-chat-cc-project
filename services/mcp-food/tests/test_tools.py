from datetime import datetime, time

import pytest
from mcp_common.testing import Caller

from app import server as module
from app.menu import kinds, load
from app.server import SERVERS

KEY = "0123456789ab"
eda, tezkor = Caller(SERVERS["yandex-eda"]), Caller(SERVERS["uzum-tezkor"])


@pytest.fixture(autouse=True)
def noon(monkeypatch: pytest.MonkeyPatch) -> None:
    at(monkeypatch, 12)


def at(monkeypatch: pytest.MonkeyPatch, hour: int) -> None:
    monkeypatch.setattr(module, "now_in_tashkent", lambda: datetime(2027, 1, 2, hour))


@pytest.mark.parametrize("call", [eda, tezkor])
async def test_tools_match_the_contract(call: Caller) -> None:
    await call.check_contract(
        reading={"search_restaurants", "get_menu", "order_status"}, writing={"create_order"}
    )


async def test_the_nearest_plov() -> None:
    found = await eda("search_restaurants", dish="плов", district="Чорсу")
    assert found["near"] == "Chorsu bozori"
    first = found["items"][0]
    assert first["name"] == "Registon Choyxonasi"
    assert [dish["name"] for dish in first["dishes"]] == ["Samarqand oshi"]
    assert (first["open_now"], first["hours"], first["delivery_fee_uzs"]) == (True, "09:00-23:00", 8_000)
    distances = [item["distance_km"] for item in found["items"]]
    assert distances == sorted(distances) and len(distances) == 4
    assert found == await eda("search_restaurants", dish="osh", district="Chorsu bozori")


@pytest.mark.parametrize(
    ("text", "dish"),
    [
        ("osh", "plov"), ("ош", "plov"), ("плова", "plov"), ("palov", "plov"), ("lag‘mon", "lagman"),
        ("somsani", "somsa"), ("самсу", "somsa"), ("пиццу", "pizza"), ("Cheeseburger", "burger"),
        ("шаурму", "lavash"), ("sushi rolls", "sushi"), ("shashlyk", "shashlik"), ("молоко", "milk"),
        ("кофе", "coffee"), ("non", "bread"),
    ],
)  # fmt: skip
def test_dishes_in_three_languages(text: str, dish: str) -> None:
    assert kinds(text) == {dish}


async def test_a_dish_by_its_own_name() -> None:
    found = (await eda("search_restaurants", dish="Pepperoni"))["items"]
    assert [[dish["name"] for dish in item["dishes"]] for item in found] == [["Pepperoni, 30 sm"]]


async def test_nothing_found() -> None:
    found = await eda("search_restaurants", dish="borsch")
    assert found["items"] == [] and "osh" in found["offered_instead"]
    assert (await eda("search_restaurants", dish="osh"))["offered_instead"] == []
    assert "Known: Chorsu bozori" in await eda.fails("search_restaurants", dish="osh", district="Samarqand")


async def test_opening_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    at(monkeypatch, 1)
    found = await tezkor("search_restaurants", open_now=True)
    assert {item["name"] for item in found["items"]} == {"Shox Burger", "Lavash House 24", "Qanot Chicken"}
    everyone = await tezkor("search_restaurants")
    assert [item["open_now"] for item in everyone["items"]] == [True] * 3 + [False] * 2
    burger = load("uzum-tezkor")["tez-shox-burger"]
    assert [burger.is_open(time(hour)) for hour in (2, 3, 9, 10)] == [True, False, False, True]


async def test_restaurant_by_name_and_its_menu() -> None:
    found = (await eda("search_restaurants", dish="bella pizza"))["items"]
    assert [item["name"] for item in found] == ["Bella Pizza"]
    menu = await eda("get_menu", restaurant_id=found[0]["id"])
    assert menu["items"] == found[0]["dishes"] and len(menu["items"]) == 5
    assert "search_restaurants" in await tezkor.fails("get_menu", restaurant_id=found[0]["id"])


async def test_a_repeated_order_is_the_same_order() -> None:
    order = {
        "restaurant_id": "eda-oqtepa-oshxona",
        "items": [{"id": "eda-oqtepa-oshxona-1", "qty": 2}, {"id": "eda-oqtepa-oshxona-4", "qty": 1}],
        "address": "Amir Temur xiyoboni",
    }
    placed = await eda("create_order", **order, idempotency_key=KEY)
    assert placed["total_uzs"] == 2 * 42_000 + 14_000 + 8_000
    assert placed == await eda("create_order", **order, idempotency_key=KEY)
    assert placed["order_id"] != (await eda("create_order", **order, idempotency_key=KEY + "c"))["order_id"]
    assert (await eda("order_status", order_id=placed["order_id"]))["status"] == "on_the_way"

    wrong = {**order, "items": [{"id": "tez-qanot-1", "qty": 1}]}
    assert "Not on the menu" in await eda.fails("create_order", **wrong, idempotency_key=KEY)
