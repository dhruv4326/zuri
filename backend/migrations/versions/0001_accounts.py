"""Customers, their users, and sign-in sessions.

The app connects as zuri_app. Row-level security limits it to the customer named in app.organization_id.
Sign-in happens before a customer is known, so it goes through three auth_ functions that run as the owner;
the app cannot read the sessions table at all.
"""

from alembic import op

revision = "0001"
down_revision = None

STATEMENTS = [
    """
    CREATE TABLE organizations (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        name text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE users (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        organization_id uuid NOT NULL REFERENCES organizations ON DELETE CASCADE,
        google_subject text NOT NULL UNIQUE,
        email text NOT NULL,
        name text NOT NULL,
        picture_url text,
        created_at timestamptz NOT NULL DEFAULT now(),
        last_sign_in_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ON users (organization_id)",
    """
    CREATE TABLE sessions (
        token_hash bytea PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
        expires_at timestamptz NOT NULL
    )
    """,
    "CREATE INDEX ON sessions (user_id)",
    # With no customer set this is NULL, which matches no rows.
    """
    CREATE FUNCTION current_organization() RETURNS uuid LANGUAGE sql STABLE
    RETURN nullif(current_setting('app.organization_id', true), '')::uuid
    """,
    "ALTER TABLE organizations ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE users ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE sessions ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_organization ON organizations TO zuri_app USING (id = current_organization())",
    "CREATE POLICY own_organization ON users TO zuri_app USING (organization_id = current_organization())",
    "GRANT SELECT ON organizations TO zuri_app",
    "GRANT SELECT (id, organization_id, email, name, picture_url) ON users TO zuri_app",
    """
    CREATE FUNCTION auth_sign_in(
        p_subject text, p_email text, p_name text, p_picture text, p_token_hash bytea, p_days int
    ) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    DECLARE
        v_user uuid;
        v_organization uuid;
    BEGIN
        -- Two first sign-ins at the same moment must not create two organizations.
        PERFORM pg_advisory_xact_lock(hashtextextended(p_subject, 0));
        UPDATE users SET email = p_email, name = p_name, picture_url = p_picture, last_sign_in_at = now()
            WHERE google_subject = p_subject RETURNING id INTO v_user;
        IF v_user IS NULL THEN
            INSERT INTO organizations (name) VALUES (p_name || '''s workspace') RETURNING id INTO v_organization;
            INSERT INTO users (organization_id, google_subject, email, name, picture_url)
                VALUES (v_organization, p_subject, p_email, p_name, p_picture) RETURNING id INTO v_user;
        END IF;
        DELETE FROM sessions WHERE user_id = v_user AND expires_at < now();
        INSERT INTO sessions VALUES (p_token_hash, v_user, now() + make_interval(days => p_days));
    END $$
    """,
    """
    CREATE FUNCTION auth_session(p_token_hash bytea) RETURNS TABLE (user_id uuid, organization_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
        SELECT u.id, u.organization_id FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = p_token_hash AND s.expires_at > now()
    $$
    """,
    """
    CREATE FUNCTION auth_sign_out(p_token_hash bytea) RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DELETE FROM sessions WHERE token_hash = p_token_hash
    $$
    """,
    "REVOKE EXECUTE ON FUNCTION auth_sign_in, auth_session, auth_sign_out FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION auth_sign_in, auth_session, auth_sign_out TO zuri_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead")
