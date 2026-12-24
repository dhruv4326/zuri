"""What was said in a call, how fast the agent replied and what it cost."""

from alembic import op

revision = "0006"
down_revision = "0005"

STATEMENTS = [
    "ALTER TABLE calls ADD UNIQUE (id, organization_id)",
    # Apart from calls, which stay for counting the limits. These go when their agent does, and after 30 days.
    """
    CREATE TABLE conversations (
        call_id uuid PRIMARY KEY,
        organization_id uuid NOT NULL DEFAULT current_organization(),
        agent_id uuid NOT NULL,
        language text NOT NULL,
        started_at timestamptz NOT NULL,
        seconds real NOT NULL,
        reply_seconds real,           -- typical wait for a reply; empty if the caller said nothing
        cost numeric(10, 6),          -- dollars; empty if a service's price is not known
        turns jsonb NOT NULL,         -- [{who, text, from, to}], in seconds from the start
        agent_sound smallint[] NOT NULL,  -- how loud each side is, 0 to 100, ten times a second
        caller_sound smallint[] NOT NULL,
        FOREIGN KEY (call_id, organization_id) REFERENCES calls (id, organization_id) ON DELETE CASCADE,
        FOREIGN KEY (agent_id, organization_id) REFERENCES agents (id, organization_id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX ON conversations (organization_id, started_at)",
    "CREATE INDEX ON conversations (agent_id, started_at)",
    "CREATE INDEX ON conversations (started_at)",
    "ALTER TABLE conversations ENABLE ROW LEVEL SECURITY",
    """
    CREATE POLICY own_organization ON conversations TO zuri_app
        USING (organization_id = current_organization() AND started_at > now() - interval '30 days')
    """,
    "GRANT SELECT, INSERT ON conversations TO zuri_app",
    # Runs as the owner because it clears every customer's old conversations.
    """
    CREATE FUNCTION forget_old_conversations() RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DELETE FROM conversations WHERE started_at <= now() - interval '30 days'
    $$
    """,
    "REVOKE EXECUTE ON FUNCTION forget_old_conversations FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION forget_old_conversations TO zuri_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
