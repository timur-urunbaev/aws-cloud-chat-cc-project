"""Restaurants and what they cook, found by what people call it."""

from dataclasses import dataclass
from datetime import time
from difflib import get_close_matches

from mcp_common import fixture
from mcp_common.places import Point, normalize

MIN_LETTERS = 3
MIN_SIMILARITY = 0.8


@dataclass(frozen=True)
class Item:
    id: str
    dish: str
    name: str
    price_uzs: int


@dataclass(frozen=True)
class Restaurant(Point):
    id: str
    name: str
    rating: float
    opens: str
    closes: str
    menu: tuple[Item, ...]

    def is_open(self, now: time) -> bool:
        opens, closes = time.fromisoformat(self.opens), time.fromisoformat(self.closes)
        if opens < closes:
            return opens <= now < closes
        return now >= opens or now < closes  # past midnight, or round the clock


def load(service: str) -> dict[str, Restaurant]:
    return {
        row["id"]: Restaurant(
            **{key: value for key, value in row.items() if key != "menu"},
            menu=tuple(Item(id=f"{row['id']}-{i}", **item) for i, item in enumerate(row["menu"], 1)),
        )
        for row in fixture("restaurants")[service]
    }


DISHES: dict[str, str] = {
    normalize(alias): dish for dish, aliases in fixture("dishes").items() for alias in aliases
}


def same(word: str, asked: str) -> bool:
    """Endings differ: "somsani", "плова"."""
    return asked.startswith(word) or (len(asked) >= MIN_LETTERS and word.startswith(asked))


def kinds(text: str) -> set[str]:
    """Kinds of dishes that are meant: "osh" and "плов" are the same."""
    asked = normalize(text).split()
    if exact := {DISHES[word] for word in asked if word in DISHES}:
        return exact
    words = [word for word in asked if len(word) >= MIN_LETTERS]
    return {dish for alias, dish in DISHES.items() if any(same(alias, word) for word in words)} or {
        DISHES[close]
        for word in words
        for close in get_close_matches(word, DISHES, n=1, cutoff=MIN_SIMILARITY)
    }


def find_items(restaurant: Restaurant, text: str) -> list[Item]:
    """All that fits. The name of the restaurant itself stands for the whole menu."""
    asked = normalize(text)
    if asked not in DISHES and len(asked) >= MIN_LETTERS:
        if f" {asked}" in f" {normalize(restaurant.name)}":
            return list(restaurant.menu)
        if named := [item for item in restaurant.menu if f" {asked}" in f" {normalize(item.name)}"]:
            return named
    wanted = kinds(text)
    return [item for item in restaurant.menu if item.dish in wanted]
