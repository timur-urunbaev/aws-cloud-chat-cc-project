"""The catalogue: specs/002-mcp-services/contracts/registry-api.openapi.yaml."""

import hmac
import uuid
from typing import Annotated, Any, Literal

from api_common.auth import CurrentUser
from api_common.db import Session
from api_common.errors import ApiError
from api_common.models import Health, MCPServer, MCPTool, Service, UserServiceSetting
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()


class ServiceOut(BaseModel):
    slug: str
    name: dict[Literal["uz", "ru", "en"], str]
    category: str
    logo_url: str | None
    accent_color: str | None
    health: Health
    user_enabled: bool


class ServiceSettings(BaseModel):
    # `permissions` comes with 003. Until then sending it is an error, not silently lost.
    model_config = ConfigDict(extra="forbid")

    enabled: bool


def own_setting(user_id: uuid.UUID) -> Any:
    return and_(UserServiceSetting.service_slug == Service.slug, UserServiceSetting.user_id == user_id)


user_enabled = func.coalesce(UserServiceSetting.enabled, True)


def matches(service: Service, query: str) -> bool:
    """Whether the slug or a word of a name begins with the query."""
    names = (service.slug, service.name_uz, service.name_ru, service.name_en)
    words = [word for name in names for word in (name, *name.replace("-", " ").split())]
    return any(word.casefold().startswith(query) for word in words)


@router.get("/services")
async def list_services(
    user: CurrentUser, session: Session, q: Annotated[str, Query(max_length=50)] = ""
) -> list[ServiceOut]:
    rows = await session.execute(
        select(Service, MCPServer.health, user_enabled)
        .join(MCPServer, MCPServer.id == Service.mcp_server_id)
        .outerjoin(UserServiceSetting, own_setting(user.id))
        .where(Service.enabled)
        .order_by(Service.sort_order, Service.slug)
    )
    return [
        ServiceOut(
            slug=service.slug,
            name={"uz": service.name_uz, "ru": service.name_ru, "en": service.name_en},
            category=service.category,
            logo_url=service.logo_url,
            accent_color=service.accent_color,
            health=health,
            user_enabled=enabled,
        )
        for service, health, enabled in rows
        if matches(service, q.strip().casefold())
    ]


@router.put("/services/{slug}/settings")
async def change_settings(
    slug: str, settings: ServiceSettings, user: CurrentUser, session: Session, request: Request
) -> ServiceSettings:
    service = await session.get(Service, slug)
    if service is None or not service.enabled:
        raise ApiError(404, "service_not_found", user.language)
    await session.execute(
        insert(UserServiceSetting)
        .values(user_id=user.id, service_slug=slug, enabled=settings.enabled)
        .on_conflict_do_update(
            index_elements=[UserServiceSetting.user_id, UserServiceSetting.service_slug],
            set_={"enabled": settings.enabled},
        )
    )
    await session.commit()
    await request.app.state.cache.invalidate()
    return settings


def check_internal_token(request: Request) -> None:
    expected = f"Bearer {request.app.state.internal_token}".encode()
    if not hmac.compare_digest(request.headers.get("authorization", "").encode(), expected):
        raise ApiError(401, "unauthorized")


async def read_tools(session: AsyncSession, user_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = await session.execute(
        select(MCPTool, MCPServer.url, MCPServer.auth_secret)
        .join(Service, Service.slug == MCPTool.service_slug)
        .join(MCPServer, MCPServer.id == MCPTool.server_id)
        .outerjoin(UserServiceSetting, own_setting(user_id))
        .where(
            MCPTool.enabled,
            MCPTool.input_schema.is_not(None),
            Service.enabled,
            MCPServer.health == "healthy",
            user_enabled,
        )
        # Always in the same order: the model provider caches the list.
        .order_by(Service.sort_order, MCPTool.name)
    )
    return [
        {
            "name": tool.name,
            "service": tool.service_slug,
            "description": tool.description,
            "input_schema": tool.input_schema,
            "policy": tool.policy,
            "max_amount_uzs": tool.max_amount_uzs,
            "url": url,
            "auth_secret": auth_secret,
        }
        for tool, url, auth_secret in rows
    ]


@router.get("/internal/effective-tools/{user_id}", dependencies=[Depends(check_internal_token)])
async def effective_tools(user_id: uuid.UUID, session: Session, request: Request) -> list[dict[str, Any]]:
    """What the model may see. Called by chat-api before every reply."""
    cache = request.app.state.cache
    version = await cache.version()
    tools: list[dict[str, Any]] | None = await cache.get(user_id, version)
    if tools is None:
        tools = await read_tools(session, user_id)
        await cache.put(user_id, version, tools)
    return tools
