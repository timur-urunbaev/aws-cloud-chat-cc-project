"""What the model is told and what it remembers."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Message
from app.llm.base import ChatMessage, ChatRequest, Language

HISTORY_MESSAGES = 20

# Without dates, names or anything else that changes: providers cache the prompt.
SYSTEM = {
    "uz": """Sen Xop, O'zbekistondagi foydalanuvchilar uchun yordamchisan.
Foydalanuvchi yozgan tilda javob ber. O'zbekcha javoblarni lotin alifbosida yoz.
Qisqa va aniq yoz. Bilmagan narsangni o'ylab topma, bilmasligingni ayt.
Biror ishni bajarganingni faqat vosita uni tasdiqlagan bo'lsa ayt.""",
    "ru": """Ты Xop, помощник для пользователей в Узбекистане.
Отвечай на том языке, на котором пишет пользователь. По-узбекски пиши латиницей.
Пиши коротко и по делу. Не выдумывай: если не знаешь, так и скажи.
Говори, что действие выполнено, только если это подтвердил инструмент.""",
    "en": """You are Xop, an assistant for people in Uzbekistan.
Answer in the language the user writes in. Write Uzbek in the Latin script.
Be short and concrete. Do not make things up: if you do not know, say so.
Say that an action is done only if a tool has confirmed it.""",
}


def build_request(language: Language, history: Sequence[Message]) -> ChatRequest:
    """`history` is in order and ends with the new message of the user."""
    messages = [ChatMessage(m.role, m.content) for m in history if m.content]  # type: ignore[arg-type]
    # The cut may fall in the middle of an exchange, but a conversation starts with the user.
    first = next(i for i, m in enumerate(messages) if m.role == "user")
    return ChatRequest(system=SYSTEM[language], language=language, messages=messages[first:])


async def load_history(session: AsyncSession, conversation_id: uuid.UUID) -> list[Message]:
    latest = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(HISTORY_MESSAGES)
    )
    saved = latest.all()[::-1]
    # Of several replies to one question only the last counts. After a question that is
    # being asked again there is none yet.
    last_question = max((i for i, m in enumerate(saved) if m.role == "user"), default=-1)
    replies = [*(m.role == "assistant" for m in saved[1:]), False]
    history: list[Message] = []
    for i, message in enumerate(saved):
        if message.role == "assistant" and (replies[i] or i > last_question):
            continue
        if message.status != "failed":
            history.append(message)
        elif history and history[-1].role == "user":
            # Also without the question: one that was refused would be refused again.
            history.pop()
    return history
