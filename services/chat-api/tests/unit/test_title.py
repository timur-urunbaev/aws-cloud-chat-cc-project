import pytest

from app.llm.base import LLMError
from app.orchestrator.title import SUMMARY_CHARACTERS, TITLE_CHARACTERS, build_title_request, parse_title


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Такси в аэропорт\nЦена и время поездки", ("Такси в аэропорт", "Цена и время поездки")),
        ('\n**"Taxi"**\n\n  A ride  to the airport.\nmore', ("Taxi", "A ride to the airport.")),
        ("Oʻzbekiston boʻylab sayohat", ("Oʻzbekiston boʻylab sayohat",) * 2),
        ("a\0b\nc", ("ab", "c")),
    ],
)
def test_parse(text: str, expected: tuple[str, str]) -> None:
    assert parse_title(text) == expected


@pytest.mark.parametrize("word", ["word ", "xx"])
def test_long_lines_are_cut(word: str) -> None:
    title, summary = parse_title(f"{word * 100}\n{word * 100}")
    assert TITLE_CHARACTERS - 10 < len(title) <= TITLE_CHARACTERS
    assert SUMMARY_CHARACTERS - 10 < len(summary) <= SUMMARY_CHARACTERS
    assert title[-1] == summary[-1] == "…"


@pytest.mark.parametrize("text", ["", " \n ", '""\n**'])
def test_nothing_to_use(text: str) -> None:
    with pytest.raises(LLMError):
        parse_title(text)


def test_request_is_short() -> None:
    request = build_title_request("uz", "q" * 4000, "a" * 50_000)
    assert len(request.messages[0].content[0]["text"]) < 4100
    assert "Latin" in request.system
