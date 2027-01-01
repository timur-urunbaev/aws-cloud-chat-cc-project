"""Checks the bearer token and finds the user it belongs to."""

import asyncio
import time
from dataclasses import dataclass
from typing import Annotated, Any, Protocol

import httpx
import jwt
import structlog
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.config import Settings
from app.db.models import User, uuid7
from app.db.session import Session
from app.errors import ApiError

log = structlog.get_logger()

ADMIN_GROUP = "admins"  # infra/modules/auth
JWKS_MIN_REFRESH_SECONDS = 60

# Not a secret: config.py accepts dev tokens only with ENVIRONMENT=local.
DEV_KEY = "local-development-only-not-a-secret"


@dataclass(frozen=True)
class Identity:
    sub: str
    is_admin: bool


class InvalidTokenError(Exception):
    pass


class TokenVerifier(Protocol):
    async def verify(self, token: str) -> Identity: ...


def identity(claims: dict[str, Any]) -> Identity:
    return Identity(sub=claims["sub"], is_admin=ADMIN_GROUP in claims.get("cognito:groups", []))


class DevVerifier:
    async def verify(self, token: str) -> Identity:
        try:
            return identity(
                jwt.decode(token, DEV_KEY, algorithms=["HS256"], options={"require": ["exp", "sub"]})
            )
        except jwt.PyJWTError as error:
            raise InvalidTokenError(str(error)) from error


class CognitoVerifier:
    """Accepts access tokens of our app client. Id tokens are meant for the web app."""

    def __init__(self, issuer: str, client_id: str, http: httpx.AsyncClient) -> None:
        self.issuer = issuer
        self.client_id = client_id
        self.http = http
        self.keys: dict[str, jwt.PyJWK] = {}
        self.loaded_at = float("-inf")
        self.lock = asyncio.Lock()

    async def verify(self, token: str) -> Identity:
        try:
            key = await self.find_key(jwt.get_unverified_header(token).get("kid", ""))
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self.issuer,
                options={"require": ["exp", "iss", "sub"], "verify_aud": False},  # access tokens have no aud
            )
        except jwt.PyJWTError as error:
            raise InvalidTokenError(str(error)) from error
        if claims.get("token_use") != "access" or claims.get("client_id") != self.client_id:
            raise InvalidTokenError("not an access token of this app")
        return identity(claims)

    async def find_key(self, kid: str) -> jwt.PyJWK:
        if kid not in self.keys:
            async with self.lock:
                # Limited, so that forged tokens cannot make us flood Cognito.
                if kid not in self.keys and time.monotonic() - self.loaded_at > JWKS_MIN_REFRESH_SECONDS:
                    await self.load_keys()
        if kid not in self.keys:
            raise InvalidTokenError("unknown signing key")
        return self.keys[kid]

    async def load_keys(self) -> None:
        try:
            response = await self.http.get(f"{self.issuer}/.well-known/jwks.json", timeout=5)
            response.raise_for_status()
        except httpx.HTTPError as error:
            # Not the client's fault, and not cached: the next request tries again.
            log.error("jwks_unavailable", error=repr(error))
            raise ApiError(503, "auth_unavailable", "Sign-in cannot be checked right now.") from error
        self.keys = {key.key_id: key for key in jwt.PyJWKSet.from_dict(response.json()).keys if key.key_id}
        self.loaded_at = time.monotonic()


def create_verifier(settings: Settings, http: httpx.AsyncClient) -> TokenVerifier:
    if settings.auth_mode == "dev":
        return DevVerifier()
    return CognitoVerifier(settings.cognito_issuer, settings.cognito_client_id, http)


async def current_user(request: Request, session: Session) -> User:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    try:
        if scheme.lower() != "bearer" or not token:
            raise InvalidTokenError("no bearer token")
        who = await request.app.state.verifier.verify(token)
    except InvalidTokenError as error:
        log.info("unauthorized", reason=str(error))
        raise ApiError(
            401, "unauthorized", "Sign in again.", headers={"WWW-Authenticate": "Bearer"}
        ) from error

    role = "admin" if who.is_admin else "user"
    user = await session.scalar(select(User).where(User.cognito_sub == who.sub))
    if user is None or user.role != role:
        # One statement, because the web app sends several first requests at once.
        statement = (
            insert(User)
            .values(id=uuid7(), cognito_sub=who.sub, role=role)
            .on_conflict_do_update(index_elements=[User.cognito_sub], set_={"role": role})
            .returning(User)
        )
        user = (await session.scalars(statement, execution_options={"populate_existing": True})).one()
        await session.commit()
    structlog.contextvars.bind_contextvars(user_id=str(user.id))
    return user


CurrentUser = Annotated[User, Depends(current_user)]
