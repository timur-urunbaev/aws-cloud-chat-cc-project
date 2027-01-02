"""The tools of the mock Yandex Go: specs/002-mcp-services/contracts/mcp-tools.md."""

from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_common import digest, make_id
from mcp_types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from app.metro import CHANGE_MINUTES, WAIT_MINUTES, find_rides, nearest, walk_minutes
from app.places import Place, find, road_km

type Tariff = Literal["econom", "comfort", "business"]

# Start, for each km and the least, in UZS.
PRICES: dict[Tariff, tuple[int, int, int]] = {
    "econom": (5_000, 2_000, 9_000),
    "comfort": (8_000, 2_700, 14_000),
    "business": (15_000, 4_500, 30_000),
}
BUSY_HOURS = {8, 9, 18, 19}
BUSY_FACTOR = 1.3
MINUTES_PER_KM = 2.2
CITY_CENTRE = "Amir Temur xiyoboni"
DRIVERS = [
    ("Jasur", "Chevrolet Cobalt", "01 A 123 BC"),
    ("Dilshod", "Chevrolet Gentra", "01 B 456 DE"),
    ("Aziza", "BYD Song Plus", "01 C 789 FG"),
    ("Rustam", "Chevrolet Onix", "01 D 321 HJ"),
]

READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)
CANCEL = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True)

# `from` is a word of Python, hence the alias.
Start = Annotated[str, Field(alias="from", max_length=200, description="Start: a landmark or a district")]
End = Annotated[str, Field(max_length=200, description="Destination: a landmark or a district")]
Time = Annotated[
    str | None,
    Field(
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="Time of departure in Tashkent, HH:MM. Omit for now"
    ),
]
RideId = Annotated[str, Field(pattern=r"^ride-[0-9a-f]{12}$")]
Key = Annotated[str, Field(min_length=8, max_length=100)]


class Way(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    start: str = Field(alias="from")
    to: str


class Fare(Way):
    tariff: Tariff
    price_uzs: int
    eta_min: int = Field(description="Minutes until the car arrives")
    trip_min: int
    distance_km: float


class Driver(BaseModel):
    name: str
    car: str
    plate: str


class Booking(BaseModel):
    ride_id: str
    status: Literal["booked"]
    price_uzs: int
    driver: Driver


class RideStatus(BaseModel):
    status: Literal["driver_on_the_way", "in_progress", "completed"]
    eta_min: int
    driver: Driver


class Cancelled(BaseModel):
    status: Literal["cancelled"]


class Scooter(BaseModel):
    id: str
    distance_m: int
    battery_percent: int
    price_per_min_uzs: int


class Scooters(BaseModel):
    near: str
    items: list[Scooter]


class Step(Way):
    kind: Literal["walk", "metro"]
    line: str | None = None
    duration_min: int


class Route(BaseModel):
    steps: list[Step]
    duration_min: int


server = MCPServer("yandex-go", version="0.1.0")


def two_places(start: str, end: str) -> tuple[Place, Place]:
    a, b = find(start), find(end)
    if a == b:
        raise ToolError(f"The start and the destination are the same place: {a.name}.")
    return a, b


def fare(start: str, to: str, time: str | None, tariff: Tariff) -> Fare:
    a, b = two_places(start, to)
    km = road_km(a, b)
    base, per_km, least = PRICES[tariff]
    price = max(base + per_km * km, least)
    if time and int(time[:2]) in BUSY_HOURS:
        price *= BUSY_FACTOR
    return Fare(
        start=a.name,
        to=b.name,
        tariff=tariff,
        price_uzs=round(price / 500) * 500,
        eta_min=3 + digest(a.name, tariff) % 6,
        trip_min=max(3, round(km * MINUTES_PER_KM)),
        distance_km=km,
    )


def driver_of(ride_id: str) -> Driver:
    name, car, plate = DRIVERS[digest(ride_id) % len(DRIVERS)]
    return Driver(name=name, car=car, plate=plate)


@server.tool(annotations=READ)
def estimate_fare(to: End, start: Start = CITY_CENTRE, time: Time = None, tariff: Tariff = "econom") -> Fare:
    """Price of a taxi ride in Tashkent in UZS, minutes until the car arrives and the distance.

    Without `from` the ride starts in the city centre: tell the user so.
    """
    return fare(start, to, time, tariff)


@server.tool(annotations=WRITE)
def book_ride(start: Start, to: End, tariff: Tariff, idempotency_key: Key, time: Time = None) -> Booking:
    """Order a taxi in Tashkent."""
    price = fare(start, to, time, tariff).price_uzs
    ride_id = make_id("ride", idempotency_key)
    return Booking(ride_id=ride_id, status="booked", price_uzs=price, driver=driver_of(ride_id))


@server.tool(annotations=READ)
def ride_status(ride_id: RideId) -> RideStatus:
    """Where an ordered taxi is."""
    # Nothing is stored, so every ride that could exist is on its way.
    return RideStatus(status="driver_on_the_way", eta_min=1 + digest(ride_id) % 8, driver=driver_of(ride_id))


@server.tool(annotations=CANCEL)
def cancel_ride(ride_id: RideId, idempotency_key: Key) -> Cancelled:
    """Cancel an ordered taxi."""
    return Cancelled(status="cancelled")


@server.tool(annotations=READ)
def scooters_nearby(location: End) -> Scooters:
    """Free electric scooters near a place in Tashkent, the nearest first."""
    place = find(location)
    items = [
        Scooter(
            id=f"YG-{seed % 9000 + 1000}",
            distance_m=60 + seed % 540,
            battery_percent=35 + seed % 65,
            price_per_min_uzs=900,
        )
        for seed in (digest(place.name, str(i)) for i in range(3))
    ]
    return Scooters(near=place.name, items=sorted(items, key=lambda item: item.distance_m))


@server.tool(annotations=READ)
def transit_route(start: Start, to: End) -> Route:
    """The way between two places in Tashkent by metro and on foot."""
    a, b = two_places(start, to)
    enter, leave = nearest(a), nearest(b)
    rides = find_rides(enter, leave)
    if not rides:
        minutes = walk_minutes(a, b)
        return Route(
            steps=[Step(kind="walk", start=a.name, to=b.name, duration_min=minutes)], duration_min=minutes
        )
    steps = [
        Step(kind="walk", start=a.name, to=f"{enter.name} metro", duration_min=walk_minutes(a, enter)),
        *(Step(kind="metro", line=r.line, start=r.start, to=r.end, duration_min=r.minutes) for r in rides),
        Step(kind="walk", start=f"{leave.name} metro", to=b.name, duration_min=walk_minutes(leave, b)),
    ]
    between = WAIT_MINUTES + CHANGE_MINUTES * (len(rides) - 1)
    return Route(steps=steps, duration_min=sum(step.duration_min for step in steps) + between)
