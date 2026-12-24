"""Calls from customers' own websites."""

from alembic import op

revision = "0004"
down_revision = "0003"

STATEMENTS = [
    """
    ALTER TABLE agents
        ADD websites text[] NOT NULL DEFAULT '{}',
        ADD calls_per_day int NOT NULL DEFAULT 20 CHECK (calls_per_day > 0),
        ADD visitor_calls_per_hour int NOT NULL DEFAULT 5 CHECK (visitor_calls_per_hour > 0),
        ADD button_color text NOT NULL DEFAULT '#0c5f4c'
    """,
    # Both are empty for a test call. The visitor is a keyed hash of their network address, kept for an hour.
    "ALTER TABLE calls ADD website text, ADD visitor bytea",
    # Visitors are not signed in, so these two run as the owner and give out only what the button needs.
    """
    CREATE FUNCTION website_agent(p_agent uuid)
    RETURNS TABLE (name text, language text, greeting text, button_color text, websites text[])
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
        SELECT name, language, greeting, button_color, websites FROM agents WHERE id = p_agent
    $$
    """,
    """
    CREATE FUNCTION start_website_call(
        p_agent uuid, p_website text, p_visitor bytea, p_customer_limit int, p_platform_limit int
    )
    RETURNS TABLE (call_id uuid, organization uuid, problem text)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    DECLARE
        v_agent agents;
        v_today timestamptz := date_trunc('day', now(), 'UTC');
        v_problem text;
    BEGIN
        SELECT * INTO v_agent FROM agents WHERE id = p_agent AND p_website = ANY (websites);
        IF NOT FOUND THEN
            RETURN QUERY SELECT NULL::uuid, NULL::uuid, 'not_allowed';
            RETURN;
        END IF;
        -- The same lock as start_call, so test calls and visitors cannot pass a limit together.
        PERFORM pg_advisory_xact_lock(hashtextextended('start_call', 0));
        UPDATE calls SET visitor = NULL WHERE visitor IS NOT NULL AND created_at < now() - interval '1 hour';
        IF (SELECT count(*) FROM calls WHERE agent_id = p_agent AND visitor = p_visitor)
            >= v_agent.visitor_calls_per_hour THEN
            v_problem := 'visitor_limit';
        ELSIF (SELECT count(*) FROM calls WHERE created_at >= v_today AND agent_id = p_agent AND website IS NOT NULL)
            >= v_agent.calls_per_day
            OR (SELECT count(*) FROM calls WHERE created_at >= v_today AND organization_id = v_agent.organization_id)
            >= p_customer_limit
            OR (SELECT count(*) FROM calls WHERE created_at >= v_today) >= p_platform_limit THEN
            v_problem := 'day_limit';
        END IF;
        IF v_problem IS NOT NULL THEN
            RETURN QUERY SELECT NULL::uuid, NULL::uuid, v_problem;
        ELSE
            RETURN QUERY INSERT INTO calls (organization_id, agent_id, website, visitor)
                VALUES (v_agent.organization_id, p_agent, p_website, p_visitor)
                RETURNING id, organization_id, NULL::text;
        END IF;
    END $$
    """,
    "REVOKE EXECUTE ON FUNCTION website_agent, start_website_call FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION website_agent, start_website_call TO zuri_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
