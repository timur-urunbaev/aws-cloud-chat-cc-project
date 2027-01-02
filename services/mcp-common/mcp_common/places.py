"""Finds a place by what people call it, in any of the three languages."""

import math
import re
from dataclasses import dataclass
from difflib import get_close_matches

from mcp.server.mcpserver.exceptions import ToolError

from mcp_common import fixture

ROAD_FACTOR = 1.35  # roads are longer than a straight line
MIN_SIMILARITY = 0.8
MIN_LETTERS = 4


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float


@dataclass(frozen=True)
class Place(Point):
    name: str


def normalize(text: str) -> str:
    """Lower case, without punctuation. Uzbek has several characters for the same apostrophe."""
    return " ".join(re.sub(r"[^\w\s]", " ", re.sub(r"['`ʻʼ‘’]", "", text.casefold())).split())


def load() -> tuple[list[Place], dict[str, Place]]:
    places, names = [], {}
    for row in fixture("places"):
        place = Place(row["lat"], row["lon"], row["name"]["uz"])
        places.append(place)
        for name in (*row["name"].values(), *row["aliases"]):
            names[normalize(name)] = place
    return places, names


PLACES, NAMES = load()


def find(text: str) -> Place:
    """Raises ToolError, which the model reads, if there is no such place."""
    wanted = normalize(text)
    if wanted in NAMES:
        return NAMES[wanted]
    # "Chorsu bozori, Toshkent" or "chorsuga": the longest name whose words all begin the words asked for.
    words = wanted.split()
    known = [
        name
        for name in NAMES
        if len(name) >= MIN_LETTERS and all(any(w.startswith(part) for w in words) for part in name.split())
    ]
    if known:
        return NAMES[max(known, key=len)]
    if close := get_close_matches(wanted, NAMES, n=1, cutoff=MIN_SIMILARITY):
        return NAMES[close[0]]
    examples = ", ".join(place.name for place in PLACES)
    raise ToolError(
        f"Unknown place: {text[:80]!r}. Ask for a landmark or a district nearby. Known: {examples}."
    )


def straight_km(a: Point, b: Point) -> float:
    """Exact enough within one city."""
    north = (a.lat - b.lat) * 111.2
    east = (a.lon - b.lon) * 111.2 * math.cos(math.radians((a.lat + b.lat) / 2))
    return math.hypot(north, east)


def road_km(a: Point, b: Point) -> float:
    return round(straight_km(a, b) * ROAD_FACTOR, 1)
