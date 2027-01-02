"""The tools of the mock food services: specs/002-mcp-services/contracts/mcp-tools.md."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_common import READ, WRITE, Key, digest, fixture, make_id
from mcp_common.places import Point, find, road_km
from pydantic import BaseModel, Field

from app.menu import Item, Restaurant, find_items, load

CITY_CENTRE = "Amir Temur xiyoboni"
MAX_FOUND = 5
COOKING_MINUTES = 20
MINUTES_PER_KM = 3
FREE_KM = 2
FEE_UZS = 8_000
FEE_PER_KM_UZS = 1_500

Address = Annotated[str, Field(min_length=3, max_length=200)]
RestaurantId = Annotated[str, Field(max_length=64, description="`id` from search_restaurants")]
OrderId = Annotated[str, Field(pattern=r"^order-[0-9a-f]{12}$")]


class Dish(BaseModel):
    id: str
    name: str
    price_uzs: int


class Found(BaseModel):
    id: str
    name: str
    rating: float
    distance_km: float
    eta_min: int = Field(description="Minutes until the food is delivered")
    delivery_fee_uzs: int
    open_now: bool
    hours: str
    dishes: list[Dish] = Field(description="What fits the question, or a part of the menu")


class Restaurants(BaseModel):
    near: str
    items: list[Found]
    offered_instead: list[str] = Field(
        default_factory=list, description="Only if nothing was found: dishes that can be ordered"
    )


class Menu(BaseModel):
    restaurant: str
    open_now: bool
    items: list[Dish]


class Line(BaseModel):
    id: Annotated[str, Field(max_length=64, description="`id` of a dish from get_menu")]
    qty: Annotated[int, Field(ge=1, le=20)]


class Order(BaseModel):
    order_id: str
    status: Literal["accepted"]
    total_uzs: int = Field(description="With the delivery")
    eta_min: int


class OrderStatus(BaseModel):
    status: Literal["cooking", "on_the_way", "delivered"]
    eta_min: int


def now_in_tashkent() -> datetime:
    return datetime.now(UTC) + timedelta(hours=5)


def as_dish(item: Item) -> Dish:
    return Dish(id=item.id, name=item.name, price_uzs=item.price_uzs)


def delivery(restaurant: Restaurant, to: Point) -> tuple[float, int, int]:
    """Kilometres, minutes and the fee."""
    km = road_km(restaurant, to)
    fee = FEE_UZS + round(max(0, km - FREE_KM) * FEE_PER_KM_UZS / 1000) * 1000
    return km, round(COOKING_MINUTES + digest(restaurant.id) % 10 + km * MINUTES_PER_KM), fee


def create_server(service: str) -> MCPServer:
    """Both services have the same tools and different restaurants."""
    restaurants = load(service)
    title = service.replace("-", " ").title()
    server = MCPServer(service, version="0.1.0")

    def get(restaurant_id: str) -> Restaurant:
        if restaurant_id not in restaurants:
            raise ToolError(f"No such restaurant: {restaurant_id[:64]!r}. Use search_restaurants first.")
        return restaurants[restaurant_id]

    def search_restaurants(
        dish: Annotated[
            str | None, Field(max_length=100, description="A dish, a product or the name of a restaurant")
        ] = None,
        district: Annotated[
            str, Field(max_length=200, description="Where to deliver: a landmark or a district")
        ] = CITY_CENTRE,
        *,
        open_now: Annotated[bool, Field(description="Only those that are open at the moment")] = False,
    ) -> Restaurants:
        place = find(district)
        time = now_in_tashkent().time()
        items = []
        for restaurant in restaurants.values():
            dishes = find_items(restaurant, dish) if dish else list(restaurant.menu[:3])
            is_open = restaurant.is_open(time)
            if not dishes or (open_now and not is_open):
                continue
            km, minutes, fee = delivery(restaurant, place)
            items.append(
                Found(
                    id=restaurant.id,
                    name=restaurant.name,
                    rating=restaurant.rating,
                    distance_km=km,
                    eta_min=minutes,
                    delivery_fee_uzs=fee,
                    open_now=is_open,
                    hours=f"{restaurant.opens}-{restaurant.closes}",
                    dishes=[as_dish(item) for item in dishes],
                )
            )
        items.sort(key=lambda item: (not item.open_now, item.distance_km))
        offered = {item.dish for restaurant in restaurants.values() for item in restaurant.menu}
        names = [aliases[0] for dish, aliases in fixture("dishes").items() if dish in offered]
        return Restaurants(near=place.name, items=items[:MAX_FOUND], offered_instead=[] if items else names)

    def get_menu(restaurant_id: RestaurantId) -> Menu:
        """The whole menu of a restaurant with prices in UZS."""
        restaurant = get(restaurant_id)
        return Menu(
            restaurant=restaurant.name,
            open_now=restaurant.is_open(now_in_tashkent().time()),
            items=[as_dish(item) for item in restaurant.menu],
        )

    def create_order(
        restaurant_id: RestaurantId,
        items: Annotated[list[Line], Field(min_length=1, max_length=20)],
        address: Address,
        idempotency_key: Key,
    ) -> Order:
        """Order food to an address in Tashkent."""
        restaurant = get(restaurant_id)
        prices = {item.id: item.price_uzs for item in restaurant.menu}
        if unknown := [line.id for line in items if line.id not in prices]:
            raise ToolError(f"Not on the menu of {restaurant.name}: {', '.join(unknown)}. Use get_menu.")
        _, minutes, fee = delivery(restaurant, find(address))
        return Order(
            order_id=make_id("order", idempotency_key),
            status="accepted",
            total_uzs=sum(prices[line.id] * line.qty for line in items) + fee,
            eta_min=minutes,
        )

    def order_status(order_id: OrderId) -> OrderStatus:
        """Where an order is."""
        # Nothing is stored, so every order that could exist is on its way.
        return OrderStatus(status="on_the_way", eta_min=5 + digest(order_id) % 20)

    server.add_tool(
        search_restaurants,
        description=f"Places in Tashkent that deliver with {title}: dishes with prices in UZS, the delivery "
        "fee and time, the nearest first. Without `district` the distance is from the city centre: tell the "
        "user so.",
        annotations=READ,
    )
    server.add_tool(get_menu, annotations=READ)
    server.add_tool(create_order, annotations=WRITE)
    server.add_tool(order_status, annotations=READ)
    return server


SERVERS = {service: create_server(service) for service in ("yandex-eda", "uzum-tezkor")}
