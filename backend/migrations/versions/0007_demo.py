"""Demo workspaces: anyone can open one without signing in, and it is deleted two days later."""

from alembic import op

revision = "0007"
down_revision = "0006"

STATEMENTS = [
    # The visitor is a keyed hash of a network address. It goes when the demo does.
    """
    ALTER TABLE organizations
        ADD demo boolean NOT NULL DEFAULT false,
        ADD demo_visitor bytea,
        ADD CHECK (demo = (demo_visitor IS NOT NULL))
    """,
    "CREATE INDEX ON organizations (demo_visitor) WHERE demo",
    "CREATE INDEX ON organizations (created_at) WHERE demo",
    # Adds demo to what a session says.
    "DROP FUNCTION auth_session",
    """
    CREATE FUNCTION auth_session(p_token_hash bytea) RETURNS TABLE (user_id uuid, organization_id uuid, demo boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
        SELECT u.id, u.organization_id, o.demo FROM sessions s
        JOIN users u ON u.id = s.user_id JOIN organizations o ON o.id = u.organization_id
        WHERE s.token_hash = p_token_hash AND s.expires_at > now()
    $$
    """,
    """
    CREATE FUNCTION start_demo(
        p_organization uuid, p_visitor bytea, p_token_hash bytea, p_hours int, p_visitor_limit int, p_total_limit int
    ) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    DECLARE
        v_user uuid;
    BEGIN
        -- One at a time, so simultaneous requests cannot pass a limit together.
        PERFORM pg_advisory_xact_lock(hashtextextended('start_demo', 0));
        IF (SELECT count(*) FROM organizations WHERE demo AND demo_visitor = p_visitor
                AND created_at > now() - interval '1 day') >= p_visitor_limit
            OR (SELECT count(*) FROM organizations WHERE demo AND created_at > now() - interval '1 day')
            >= p_total_limit THEN
            RETURN false;
        END IF;
        INSERT INTO organizations (id, name, demo, demo_visitor) VALUES (p_organization, 'Demo', true, p_visitor);
        INSERT INTO users (organization_id, google_subject, email, name)
            VALUES (p_organization, 'demo:' || p_organization, '', 'Demo visitor') RETURNING id INTO v_user;
        INSERT INTO sessions VALUES (p_token_hash, v_user, now() + make_interval(hours => p_hours));
        RETURN true;
    END $$
    """,
    # Sample calls are at least a day old, so they never use up today's limits.
    """
    CREATE FUNCTION add_sample_call(p_agent uuid, p_website text, p_age interval) RETURNS uuid
    LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        INSERT INTO calls (organization_id, agent_id, website, created_at, answered_at, ended_at)
        SELECT o.id, a.id, p_website, now() - p_age, now() - p_age, now() - p_age
        FROM organizations o JOIN agents a ON a.organization_id = o.id
        WHERE o.id = current_organization() AND o.demo AND a.id = p_agent AND p_age >= interval '1 day'
        RETURNING id
    $$
    """,
    # A demo's session lasts one day. Its calls stay for another, so deleting it never frees up today's limits.
    """
    CREATE FUNCTION forget_old_demos() RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DELETE FROM organizations WHERE demo AND created_at <= now() - interval '2 days'
    $$
    """,
    "DROP FUNCTION start_call",
    """
    CREATE FUNCTION start_call(
        p_agent uuid, p_customer_limit int, p_platform_limit int, p_demo_visitor_limit int, p_demo_limit int
    )
    RETURNS TABLE (call_id uuid, problem text)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    DECLARE
        v_organization organizations;
        v_today timestamptz := date_trunc('day', now(), 'UTC');
        v_problem text;
    BEGIN
        SELECT o.* INTO v_organization FROM organizations o JOIN agents a ON a.organization_id = o.id
            WHERE a.id = p_agent AND o.id = current_organization();
        IF NOT FOUND THEN
            RETURN QUERY SELECT NULL::uuid, 'no_agent';
            RETURN;
        END IF;
        -- One at a time, so simultaneous requests cannot pass a limit together.
        PERFORM pg_advisory_xact_lock(hashtextextended('start_call', 0));
        IF v_organization.demo THEN
            -- Counts all of a visitor's demos, so opening a new one gives no extra calls.
            IF (SELECT count(*) FROM calls c JOIN organizations o ON o.id = c.organization_id
                    WHERE c.created_at >= v_today AND o.demo_visitor = v_organization.demo_visitor)
                >= p_demo_visitor_limit THEN
                v_problem := 'demo_visitor_limit';
            ELSIF (SELECT count(*) FROM calls c JOIN organizations o ON o.id = c.organization_id
                    WHERE c.created_at >= v_today AND o.demo) >= p_demo_limit THEN
                v_problem := 'demo_limit';
            END IF;
        ELSIF (SELECT count(*) FROM calls WHERE created_at >= v_today AND organization_id = v_organization.id)
            >= p_customer_limit THEN
            v_problem := 'customer_limit';
        END IF;
        IF v_problem IS NULL AND (SELECT count(*) FROM calls WHERE created_at >= v_today) >= p_platform_limit THEN
            v_problem := 'platform_limit';
        END IF;
        IF v_problem IS NOT NULL THEN
            RETURN QUERY SELECT NULL::uuid, v_problem;
        ELSE
            RETURN QUERY INSERT INTO calls (organization_id, agent_id) VALUES (v_organization.id, p_agent)
                RETURNING id, NULL::text;
        END IF;
    END $$
    """,
    # A demo's agents never work on a website, because website calls have other limits.
    "ALTER FUNCTION start_website_call RENAME TO start_website_call_unchecked",
    "REVOKE EXECUTE ON FUNCTION start_website_call_unchecked FROM zuri_app",
    """
    CREATE FUNCTION start_website_call(
        p_agent uuid, p_website text, p_visitor bytea, p_customer_limit int, p_platform_limit int
    )
    RETURNS TABLE (call_id uuid, organization uuid, problem text)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    BEGIN
        IF EXISTS (SELECT 1 FROM agents a JOIN organizations o ON o.id = a.organization_id
                WHERE a.id = p_agent AND o.demo) THEN
            RETURN QUERY SELECT NULL::uuid, NULL::uuid, 'not_allowed';
        ELSE
            RETURN QUERY SELECT * FROM start_website_call_unchecked(
                p_agent, p_website, p_visitor, p_customer_limit, p_platform_limit);
        END IF;
    END $$
    """,
    """
    CREATE OR REPLACE FUNCTION website_agent(p_agent uuid)
    RETURNS TABLE (name text, language text, greeting text, button_color text, websites text[])
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
        SELECT a.name, a.language, a.greeting, a.button_color, a.websites
        FROM agents a JOIN organizations o ON o.id = a.organization_id WHERE a.id = p_agent AND NOT o.demo
    $$
    """,
    """
    REVOKE EXECUTE ON FUNCTION auth_session, start_demo, add_sample_call, forget_old_demos, start_call,
        start_website_call FROM PUBLIC
    """,
    """
    GRANT EXECUTE ON FUNCTION auth_session, start_demo, add_sample_call, forget_old_demos, start_call,
        start_website_call TO zuri_app
    """,
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
