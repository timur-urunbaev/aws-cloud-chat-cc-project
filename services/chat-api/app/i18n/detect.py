"""Finds out whether a message is Uzbek, Russian or English."""

import re

from api_common.models import Language


def words(text: str) -> frozenset[str]:
    return frozenset(text.split())


WORDS: dict[Language, frozenset[str]] = {
    "uz": words(
        """
        salom assalomu alaykum va bu shu uchun bilan qanday qanaqa menga men sen siz biz kerak qancha
        nima nega yo'q ha rahmat iltimos bugun ertaga kecha qayerda qachon bor narxi necha kim yaxshi
        ham lekin yoki emas buyurtma ber bering top toping ko'rsat taksi ovqat pul turadi bo'ladi
        салом ва бу учун билан қандай менга мен сиз керак қанча нима рахмат илтимос бугун эртага бор
        яхши ҳам лекин ёки эмас туради нархи қаерда
        """
    ),
    "ru": words(
        """
        и в на с по к у не что как я ты вы он она мы это мне меня где когда почему сколько кто для из
        до привет здравствуйте спасибо пожалуйста закажи закажите найди покажи можно хочу нужно есть
        стоит сегодня завтра какой какая какие ли бы
        """
    ),
    "en": words(
        """
        the a an is are am was be to of in on at for with and or not i you he she it we they my me
        your what how when where why who which can could do does did please hello hi hey thanks thank
        this that there want need order get find show give much many from home
        """
    ),
}
UZBEK_CYRILLIC = set("ўқғҳ")
# Letters that Uzbek Cyrillic does not use.
RUSSIAN_ONLY = set("щы")
UZBEK_ENDINGS = ("ning", "lari", "larni", "moqchiman", "yapman", "yapti", "dagi", "нинг", "лари", "моқчиман")
APOSTROPHES = str.maketrans(dict.fromkeys("ʻʼ‘’`´", "'"))


def detect_language(text: str, default: Language) -> Language:
    """`default`, the language of the profile, when the message does not tell."""
    text = text.lower().translate(APOSTROPHES)
    found = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*'?", text)
    scores = {language: sum(word in known for word in found) for language, known in WORDS.items()}

    scores["uz"] += sum(word.endswith(UZBEK_ENDINGS) for word in found)
    scores["uz"] += sum("g'" in word or ("o'" in word and word != "o'clock") for word in found)
    scores["uz"] += 2 * bool(UZBEK_CYRILLIC & set(text))
    scores["ru"] += 2 * bool(RUSSIAN_ONLY & set(text))

    best = max(scores.values())
    winners = [language for language, score in scores.items() if score == best]
    if best > 0 and len(winners) == 1:
        return winners[0]
    if default in winners:
        # No known words in Cyrillic is more likely Russian than English.
        cyrillic = re.search(r"[а-яё]", text) is not None
        return "ru" if cyrillic and default == "en" else default
    return winners[0]
