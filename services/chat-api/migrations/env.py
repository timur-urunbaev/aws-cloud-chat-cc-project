"""Runs the migrations with the settings of the service that starts them."""

import asyncio

from alembic import context
from api_common.config import ApiSettings
from api_common.db import create_engine
from api_common.models import Base
from sqlalchemy import Connection, text


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        # Two deploys at the same time must not both migrate.
        connection.execute(text("SELECT pg_advisory_xact_lock(7309)"))
        context.run_migrations()


async def main() -> None:
    engine = create_engine(ApiSettings())
    async with engine.connect() as connection:
        await connection.run_sync(migrate)
        await connection.commit()
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("offline mode is not supported")
asyncio.run(main())
