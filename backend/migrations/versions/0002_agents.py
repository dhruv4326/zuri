"""Voice agents."""

from alembic import op

revision = "0002"
down_revision = "0001"

STATEMENTS = [
    """
    CREATE TABLE agents (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        organization_id uuid NOT NULL DEFAULT current_organization() REFERENCES organizations ON DELETE CASCADE,
        name text NOT NULL,
        language text NOT NULL CHECK (language IN ('en', 'hi')),
        voice text NOT NULL,
        greeting text NOT NULL,
        instructions text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ON agents (organization_id, created_at)",
    "ALTER TABLE agents ENABLE ROW LEVEL SECURITY",
    # Applies to reading and to writing: a row cannot be added to, or moved to, another customer.
    "CREATE POLICY own_organization ON agents TO zuri_app USING (organization_id = current_organization())",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON agents TO zuri_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
