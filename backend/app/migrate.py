"""Creates the app's database login, then brings the tables up to date: python -m app.migrate"""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from .config import settings


async def create_app_login() -> None:
    engine = create_async_engine(settings.database_url("zuri_owner"), poolclass=NullPool)
    password = settings.db_app_password.replace("'", "''")
    async with engine.begin() as connection:
        exists = await connection.exec_driver_sql("SELECT 1 FROM pg_roles WHERE rolname = 'zuri_app'")
        verb = "ALTER" if exists.scalar() else "CREATE"
        await connection.exec_driver_sql(
            f"{verb} ROLE zuri_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD '{password}'"
        )
    await engine.dispose()


def main() -> None:
    asyncio.run(create_app_login())
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "migrations"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    main()
