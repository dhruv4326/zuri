"""Calls, and the daily limits on them."""

from alembic import op

revision = "0003"
down_revision = "0002"

STATEMENTS = [
    """
    CREATE TABLE calls (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        organization_id uuid NOT NULL REFERENCES organizations ON DELETE CASCADE,
        agent_id uuid REFERENCES agents ON DELETE SET NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        answered_at timestamptz,
        ended_at timestamptz
    )
    """,
    "CREATE INDEX ON calls (organization_id, created_at)",
    "CREATE INDEX ON calls (created_at)",
    "CREATE INDEX ON calls (agent_id)",
    "ALTER TABLE calls ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_organization ON calls TO zuri_app USING (organization_id = current_organization())",
    # The app cannot add or delete calls directly, so the limits below cannot be skipped.
    "GRANT SELECT, UPDATE (answered_at, ended_at) ON calls TO zuri_app",
    # Runs as the owner because the limit for the whole platform counts every customer's calls.
    """
    CREATE FUNCTION start_call(p_agent uuid, p_customer_limit int, p_platform_limit int)
    RETURNS TABLE (call_id uuid, problem text)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    DECLARE
        v_organization uuid := current_organization();
        v_today timestamptz := date_trunc('day', now(), 'UTC');
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM agents WHERE id = p_agent AND organization_id = v_organization) THEN
            RETURN QUERY SELECT NULL::uuid, 'no_agent';
            RETURN;
        END IF;
        -- One at a time, so simultaneous requests cannot pass a limit together.
        PERFORM pg_advisory_xact_lock(hashtextextended('start_call', 0));
        IF (SELECT count(*) FROM calls WHERE created_at >= v_today AND organization_id = v_organization)
            >= p_customer_limit THEN
            RETURN QUERY SELECT NULL::uuid, 'customer_limit';
        ELSIF (SELECT count(*) FROM calls WHERE created_at >= v_today) >= p_platform_limit THEN
            RETURN QUERY SELECT NULL::uuid, 'platform_limit';
        ELSE
            RETURN QUERY INSERT INTO calls (organization_id, agent_id) VALUES (v_organization, p_agent)
                RETURNING id, NULL::text;
        END IF;
    END $$
    """,
    "REVOKE EXECUTE ON FUNCTION start_call FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION start_call TO zuri_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
