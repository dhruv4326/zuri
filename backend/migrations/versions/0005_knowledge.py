"""PDFs and questions with answers, which the agent looks things up in during a call."""

from alembic import op

revision = "0005"
down_revision = "0004"

STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    # Lets the tables below insist that a source and its agent belong to the same customer.
    "ALTER TABLE agents ADD UNIQUE (id, organization_id)",
    """
    CREATE TABLE sources (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        organization_id uuid NOT NULL DEFAULT current_organization(),
        agent_id uuid NOT NULL,
        title text NOT NULL, -- the file's name, or the question
        answer text,         -- only for a question
        pages int,           -- only for a PDF
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (id, agent_id, organization_id),
        FOREIGN KEY (agent_id, organization_id) REFERENCES agents (id, organization_id) ON DELETE CASCADE,
        CHECK (num_nonnulls(answer, pages) = 1)
    )
    """,
    "CREATE INDEX ON sources (agent_id, created_at)",
    # A piece of a source, small enough to be found on its own.
    """
    CREATE TABLE passages (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        organization_id uuid NOT NULL DEFAULT current_organization(),
        agent_id uuid NOT NULL,
        source_id uuid NOT NULL,
        content text NOT NULL,
        embedding vector(384) NOT NULL,
        FOREIGN KEY (source_id, agent_id, organization_id)
            REFERENCES sources (id, agent_id, organization_id) ON DELETE CASCADE
    )
    """,
    # An agent has at most a few thousand passages. Comparing them all is fast and never misses one,
    # so there is no approximate vector index.
    "CREATE INDEX ON passages (agent_id)",
    "CREATE INDEX ON passages (source_id)",
    "ALTER TABLE sources ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE passages ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_organization ON sources TO zuri_app USING (organization_id = current_organization())",
    "CREATE POLICY own_organization ON passages TO zuri_app USING (organization_id = current_organization())",
    "GRANT SELECT, INSERT, DELETE, UPDATE (title, answer) ON sources TO zuri_app",
    "GRANT SELECT, INSERT, DELETE ON passages TO zuri_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
