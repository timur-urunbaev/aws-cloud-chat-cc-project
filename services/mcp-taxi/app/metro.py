"""The quickest way by metro and on foot."""

import heapq
import itertools
from dataclasses import dataclass

from mcp_common import fixture
from mcp_common.places import Point, straight_km

WALK_KM_PER_MINUTE = 0.08
RIDE_MINUTES = 3  # between neighbouring stations
CHANGE_MINUTES = 5
WAIT_MINUTES = 4


@dataclass(frozen=True)
class Station(Point):
    name: str
    line: str


@dataclass(frozen=True)
class Ride:
    line: str
    start: str
    end: str
    minutes: int


def load() -> tuple[list[Station], dict[Station, list[tuple[Station, int]]]]:
    metro = fixture("metro")
    lines = [
        [Station(s["lat"], s["lon"], s["name"], line["name"]) for s in line["stations"]]
        for line in metro["lines"]
    ]
    stations = [station for line in lines for station in line]
    links: dict[Station, list[tuple[Station, int]]] = {station: [] for station in stations}
    pairs = [(a, b, RIDE_MINUTES) for line in lines for a, b in itertools.pairwise(line)]
    by_name = {(s.name): s for s in stations}
    pairs += [(by_name[a], by_name[b], CHANGE_MINUTES) for a, b in metro["transfers"]]
    for a, b, minutes in pairs:
        links[a].append((b, minutes))
        links[b].append((a, minutes))
    return stations, links


STATIONS, LINKS = load()


def nearest(point: Point) -> Station:
    return min(STATIONS, key=lambda station: straight_km(point, station))


def walk_minutes(a: Point, b: Point) -> int:
    return max(1, round(straight_km(a, b) / WALK_KM_PER_MINUTE))


def find_rides(start: Station, end: Station) -> list[Ride]:
    """One ride for each line. Empty if both are the same station."""
    order = itertools.count()
    queue: list[tuple[int, int, Station, list[Station]]] = [(0, next(order), start, [start])]
    seen: set[Station] = set()
    while queue:
        minutes, _, station, path = heapq.heappop(queue)
        if station == end:
            break
        if station in seen:
            continue
        seen.add(station)
        for following, cost in LINKS[station]:
            heapq.heappush(queue, (minutes + cost, next(order), following, [*path, following]))
    rides = []
    for line, group in itertools.groupby(path, lambda s: s.line):
        stops = list(group)
        if len(stops) > 1:
            rides.append(Ride(line, stops[0].name, stops[-1].name, (len(stops) - 1) * RIDE_MINUTES))
    return rides
