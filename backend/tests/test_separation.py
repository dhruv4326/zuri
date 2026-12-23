"""One customer must never see or change another customer's data."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import engine, tenant


@pytest.fixture
async def two_customers(owner_db):
    ids = []
    for name in ("One", "Two"):
        organization = await owner_db.fetchval("INSERT INTO organizations (name) VALUES ($1) RETURNING id", name)
        await owner_db.execute(
            "INSERT INTO users (organization_id, google_subject, email, name) VALUES ($1, $2, $3, $4)",
            organization, f"sep-{organization}", f"{name}@example.com", name,
        )
        ids.append(organization)
    return ids


async def test_each_customer_sees_only_itself(two_customers):
    for organization in two_customers:
        async with tenant(organization) as connection:
            assert (await connection.execute(text("SELECT id FROM organizations"))).scalars().all() == [organization]
            seen = (await connection.execute(text("SELECT organization_id FROM users"))).scalars().all()
            assert seen == [organization]


async def test_no_customer_means_no_rows(two_customers):
    async with tenant(two_customers[0]):
        pass
    # Also proves the setting does not stay on a reused connection.
    for _ in range(5):
        async with engine.connect() as connection:
            assert (await connection.execute(text("SELECT count(*) FROM organizations"))).scalar() == 0


@pytest.mark.parametrize(
    "query",
    ["SELECT * FROM sessions", "SELECT google_subject FROM users", "DELETE FROM users", "SET ROLE zuri_owner"],
)
async def test_app_login_is_refused(two_customers, query):
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant(two_customers[0]) as connection:
            await connection.execute(text(query))


async def test_every_table_is_protected(owner_db):
    """Fails when someone adds a table and forgets its row-level security."""
    open_tables = await owner_db.fetch(
        "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p') "
        "AND NOT relrowsecurity AND relname <> 'alembic_version'"
    )
    assert open_tables == []
    role = await owner_db.fetchrow("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'zuri_app'")
    assert tuple(role) == (False, False)
