from typing import Any

import pytest
from mcp import Client

from app.server import server

KEY = "0123456789ab"


async def call(tool: str, **arguments: Any) -> dict[str, Any]:
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return dict(result.structured_content or {})


async def fails(tool: str, **arguments: Any) -> str:
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)
    assert result.is_error
    return str(result.content[0].text)  # type: ignore[union-attr]


async def test_tools_match_the_contract() -> None:
    async with Client(server) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    reading = {name for name, tool in tools.items() if tool.annotations and tool.annotations.read_only_hint}
    assert reading == {"estimate_fare", "ride_status", "scooters_nearby", "transit_route"}
    assert set(tools) - reading == {"book_ride", "cancel_ride"}
    for name in set(tools) - reading:
        assert "idempotency_key" in tools[name].input_schema["required"]
    assert tools["estimate_fare"].input_schema["required"] == ["to"]
    assert all(tool.description for tool in tools.values())


async def test_fare() -> None:
    fare = await call("estimate_fare", **{"from": "Amir Temur xiyoboni", "to": "Chorsu bozori"})
    assert fare == {
        "from": "Amir Temur xiyoboni",
        "to": "Chorsu bozori",
        "tariff": "econom",
        "price_uzs": 16_000,
        "eta_min": fare["eta_min"],
        "trip_min": 12,
        "distance_km": 5.6,
    }
    assert fare == await call("estimate_fare", to="Chorsu")  # from the centre, and always the same
    assert (await call("estimate_fare", to="Chorsu", time="18:30"))["price_uzs"] == 21_000
    assert (await call("estimate_fare", to="Chorsu", time="14:00"))["price_uzs"] == 16_000
    assert (await call("estimate_fare", to="Chorsu", tariff="business"))["price_uzs"] > 30_000


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Чорсу", "Chorsu bozori"),
        ("chorsuga", "Chorsu bozori"),
        ("Chorsu Bazaar, Tashkent", "Chorsu bozori"),
        ("рынок Чорсу", "Chorsu bozori"),
        ("АЭРОПОРТ", "Toshkent xalqaro aeroporti"),
        ("Северный вокзал", "Toshkent Shimoliy vokzali"),
        ("Южный вокзал", "Toshkent Janubiy vokzali"),
        ("Mirzo Ulugʻbek", "Mirzo Ulug'bek tumani"),
        ("Yunusobod 4-kvartal", "Yunusobod tumani"),
        ("Tashkent City Mall", "Tashkent City"),
        ("Юнусобад", "Yunusobod tumani"),
    ],
)
async def test_places(text: str, name: str) -> None:
    assert (await call("scooters_nearby", location=text))["near"] == name


async def test_mistakes_are_explained() -> None:
    assert "Known: Chorsu bozori" in await fails("estimate_fare", to="Samarqand, Registon")
    assert "same place" in await fails("estimate_fare", **{"from": "Чорсу", "to": "Chorsu"})
    assert "time" in await fails("estimate_fare", to="Chorsu", time="at seven")
    assert "ride_id" in await fails("ride_status", ride_id="1; DROP TABLE")


async def test_a_repeated_booking_is_the_same_ride() -> None:
    order = {"from": "Chorsu", "to": "aeroport", "tariff": "comfort"}
    ride = await call("book_ride", **order, idempotency_key=KEY)
    assert ride == await call("book_ride", **order, idempotency_key=KEY)
    assert ride["ride_id"] != (await call("book_ride", **order, idempotency_key=KEY + "c"))["ride_id"]
    status = await call("ride_status", ride_id=ride["ride_id"])
    assert status["driver"] == ride["driver"]
    assert await call("cancel_ride", ride_id=ride["ride_id"], idempotency_key=KEY) == {"status": "cancelled"}


async def test_route_with_a_change() -> None:
    route = await call("transit_route", **{"from": "Chorsu", "to": "Yunusobod"})
    metro = [(s["line"], s["from"], s["to"]) for s in route["steps"] if s["kind"] == "metro"]
    assert [line for line, _, _ in metro] in (
        ["O'zbekiston", "Yunusobod"],
        ["O'zbekiston", "Chilonzor", "Yunusobod"],
    )
    assert metro[0][1] == "Chorsu" and metro[-1][2] == "Yunusobod"
    assert route["duration_min"] > sum(s["duration_min"] for s in route["steps"])


async def test_short_way_is_on_foot() -> None:
    route = await call("transit_route", **{"from": "Mustaqillik maydoni", "to": "Broadway"})
    assert [s["kind"] for s in route["steps"]] == ["walk"]
