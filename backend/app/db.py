from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from .config import settings

# This login cannot skip row-level security, whatever a query says.
engine = create_async_engine(settings.database_url("zuri_app"), pool_pre_ping=True)


@asynccontextmanager
async def tenant(organization_id: UUID, engine: AsyncEngine = engine):
    """A transaction in which Postgres shows and accepts only this customer's rows.

    The setting ends with the transaction, so a pooled connection never carries it to the next request.
    """
    async with engine.begin() as connection:
        await connection.execute(
            text("SELECT set_config('app.organization_id', :id, true)"), {"id": str(organization_id)}
        )
        yield connection
