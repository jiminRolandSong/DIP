"""Independent identity store. Only the lab administrator provisions the schema."""

from alembic import op

revision = "t001"
down_revision = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE tenancy.organization (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        name text NOT NULL CHECK (length(name) BETWEEN 1 AND 64)
    );
    CREATE TABLE tenancy.account (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        handle text UNIQUE NOT NULL CHECK (handle ~ '^[a-z0-9_]{3,32}$'),
        password_hash text NOT NULL,
        organization_id uuid UNIQUE NOT NULL REFERENCES tenancy.organization
    );
    CREATE TABLE tenancy.session (
        digest text PRIMARY KEY CHECK (digest ~ '^[a-f0-9]{64}$'),
        account_id uuid NOT NULL REFERENCES tenancy.account ON DELETE CASCADE,
        expires timestamptz NOT NULL
    );
    CREATE INDEX session_expiry ON tenancy.session(expires);
    CREATE INDEX session_account ON tenancy.session(account_id,expires);

    CREATE FUNCTION tenancy.register(handle text, encoded text, label text)
    RETURNS uuid LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
        WITH created AS (
            INSERT INTO tenancy.organization(name) VALUES ($3) RETURNING id
        )
        INSERT INTO tenancy.account(handle,password_hash,organization_id)
        SELECT $1,$2,id FROM created RETURNING id
    $$;
    CREATE FUNCTION tenancy.credentials(text)
    RETURNS TABLE(id uuid, encoded text) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
        SELECT id,password_hash FROM tenancy.account WHERE handle=$1
    $$;
    CREATE FUNCTION tenancy.issue(uuid,text)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    BEGIN
        PERFORM 1 FROM tenancy.account WHERE id=$1 FOR UPDATE;
        DELETE FROM tenancy.session WHERE expires <= now();
        DELETE FROM tenancy.session WHERE digest IN (
            SELECT digest FROM tenancy.session WHERE account_id=$1 ORDER BY expires DESC OFFSET 7
        );
        INSERT INTO tenancy.session VALUES ($2,$1,now()+interval '30 minutes');
    END
    $$;
    CREATE FUNCTION tenancy.identity(text)
    RETURNS TABLE(handle text, organization_id uuid, organization text)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
        SELECT a.handle,o.id,o.name FROM tenancy.session s
        JOIN tenancy.account a ON a.id=s.account_id
        JOIN tenancy.organization o ON o.id=a.organization_id
        WHERE s.digest=$1 AND s.expires > now()
    $$;
    CREATE FUNCTION tenancy.sign_out(text)
    RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DELETE FROM tenancy.session WHERE digest=$1
    $$;

    REVOKE ALL ON SCHEMA tenancy FROM PUBLIC;
    REVOKE ALL ON ALL TABLES IN SCHEMA tenancy FROM PUBLIC,workspace;
    REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA tenancy FROM PUBLIC;
    GRANT USAGE ON SCHEMA tenancy TO workspace;
    GRANT EXECUTE ON FUNCTION tenancy.register(text,text,text),tenancy.credentials(text),
        tenancy.issue(uuid,text),tenancy.identity(text),tenancy.sign_out(text) TO workspace;
    """)


def downgrade() -> None:
    raise RuntimeError("Account deletion requires a separate data retention decision")
