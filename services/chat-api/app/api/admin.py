"""What the models cost, for admins."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any

from api_common.auth import CurrentUser
from api_common.db import Session
from api_common.errors import ApiError
from api_common.models import LLMCall, Message
from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import Select, func, literal, select, union_all

router = APIRouter(prefix="/admin")

DEFAULT_DAYS = 30
MAX_DAYS = 366


class Totals(BaseModel):
    replies: int
    tokens_in: int
    tokens_out: int
    tokens_cached: int
    cost_usd: float


class ModelDay(Totals):
    day: date
    provider: str
    model: str


class UsageReport(BaseModel):
    """Days are in UTC, like the bills of the providers."""

    first_day: date
    last_day: date
    items: list[ModelDay]
    total: Totals


def rows(table: type[Message] | type[LLMCall], start: datetime, end: datetime) -> Select[*tuple[Any, ...]]:
    return select(
        func.date(func.timezone("UTC", table.created_at)).label("day"),
        table.provider,
        table.model,
        literal(1 if table is Message else 0).label("replies"),
        table.tokens_in,
        table.tokens_out,
        table.tokens_cached,
        table.cost_usd,
    ).where(table.provider.is_not(None), table.created_at >= start, table.created_at < end)


@router.get("/usage")
async def get_usage(
    user: CurrentUser,
    session: Session,
    first: Annotated[date | None, Query(alias="from")] = None,
    last: Annotated[date | None, Query(alias="to")] = None,
) -> UsageReport:
    if user.role != "admin":
        raise ApiError(403, "forbidden", user.language)
    try:
        last = last or datetime.now(UTC).date()
        first = first or last - timedelta(days=DEFAULT_DAYS - 1)
        start = datetime.combine(first, time(), UTC)
        end = datetime.combine(last + timedelta(days=1), time(), UTC)
    except OverflowError as error:
        raise ApiError(422, "invalid_request", user.language) from error
    if not timedelta(0) < end - start <= timedelta(days=MAX_DAYS):
        raise ApiError(422, "invalid_request", user.language)

    calls = union_all(rows(Message, start, end), rows(LLMCall, start, end)).subquery()
    key = (calls.c.day, calls.c.provider, calls.c.model)
    numbers = [func.sum(calls.c[name]).label(name) for name in Totals.model_fields]
    found = (await session.execute(select(*key, *numbers).group_by(*key).order_by(*key))).mappings().all()
    return UsageReport(
        first_day=first,
        last_day=last,
        items=[ModelDay.model_validate(dict(row)) for row in found],
        total=Totals.model_validate({name: sum(row[name] for row in found) for name in Totals.model_fields}),
    )
