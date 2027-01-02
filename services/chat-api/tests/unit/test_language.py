import pytest
from api_common.error_texts import ERRORS

from app.i18n.detect import detect_language


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Chorsuga taksi qancha turadi?", "uz"),
        ("Menga palov buyurtma qiling", "uz"),
        ("O‘zbekiston poytaxti", "uz"),
        ("Салом, менга такси керак", "uz"),
        ("Қанча туради", "uz"),
        ("Закажи такси до аэропорта", "ru"),
        ("Погода", "ru"),
        ("Menga такси закажи пожалуйста в аэропорт", "ru"),
        ("How much is a taxi to the airport?", "en"),
        ("It's 5 o'clock", "en"),
    ],
)
def test_detect(text: str, language: str) -> None:
    assert detect_language(text, "en") == language


def test_profile_language_when_unclear() -> None:
    assert [detect_language(t, "ru") for t in ("ok", "123", "👍")] == ["ru"] * 3


def test_every_error_has_every_language() -> None:
    assert all(set(texts) == {"uz", "ru", "en"} for texts in ERRORS.values())
