"""Messages shown to the user, by error code and language."""

ERRORS: dict[str, dict[str, str]] = {
    "unauthorized": {
        "uz": "Qaytadan kiring.",
        "ru": "Войдите снова.",
        "en": "Sign in again.",
    },
    "auth_unavailable": {
        "uz": "Hozir kirishni tekshirib bo'lmayapti. Birozdan keyin urinib ko'ring.",
        "ru": "Сейчас не удаётся проверить вход. Попробуйте чуть позже.",
        "en": "Sign-in cannot be checked right now. Try again shortly.",
    },
    "invalid_request": {
        "uz": "So'rov noto'g'ri.",
        "ru": "Неверный запрос.",
        "en": "The request is not valid.",
    },
    "not_found": {
        "uz": "Suhbat topilmadi.",
        "ru": "Диалог не найден.",
        "en": "Conversation not found.",
    },
    "service_not_found": {
        "uz": "Xizmat topilmadi.",
        "ru": "Сервис не найден.",
        "en": "Service not found.",
    },
    "already_streaming": {
        "uz": "Oldingi javob hali tugamadi.",
        "ru": "Предыдущий ответ ещё не закончен.",
        "en": "The previous reply is not finished yet.",
    },
    "rate_limited": {
        "uz": "Xabarlar juda ko'p. Bir daqiqadan keyin urinib ko'ring.",
        "ru": "Слишком много сообщений. Попробуйте через минуту.",
        "en": "Too many messages. Try again in a minute.",
    },
    "budget_exceeded": {
        "uz": "Bu suhbat limitga yetdi. Yangi suhbat boshlang.",
        "ru": "Этот диалог достиг лимита. Начните новый.",
        "en": "This conversation has reached its limit. Start a new one.",
    },
    "forbidden": {
        "uz": "Bu faqat administratorlar uchun.",
        "ru": "Это доступно только администраторам.",
        "en": "This is only for administrators.",
    },
    "llm_unavailable": {
        "uz": "Yordamchi hozir javob bera olmayapti. Qayta urinib ko'ring.",
        "ru": "Помощник сейчас не может ответить. Попробуйте ещё раз.",
        "en": "The assistant cannot answer right now. Try again.",
    },
    "refused": {
        "uz": "Bu so'rov bo'yicha yordam bera olmayman.",
        "ru": "С этим запросом я помочь не могу.",
        "en": "I cannot help with this request.",
    },
    "internal": {
        "uz": "Xatolik yuz berdi. Qayta urinib ko'ring.",
        "ru": "Произошла ошибка. Попробуйте ещё раз.",
        "en": "Something went wrong. Try again.",
    },
}


def error_text(code: str, language: str) -> str:
    return ERRORS[code][language]
