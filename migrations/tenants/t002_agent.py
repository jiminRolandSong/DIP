"""Organization-bound installations and transaction counter samples."""

from alembic import op

revision = "t002"
down_revision = "t001"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE tenancy.installation (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        organization_id uuid NOT NULL REFERENCES tenancy.organization,
        token_hash text UNIQUE NOT NULL CHECK (token_hash ~ '^[a-f0-9]{64}$'),
        revoked_at timestamptz,
        last_slot bigint
    );
    CREATE INDEX installation_owner ON tenancy.installation (organization_id);
    CREATE TABLE tenancy.counter_sample (
        installation_id uuid REFERENCES tenancy.installation,
        slot bigint CHECK (slot % 15 = 0),
        commits bigint NOT NULL CHECK (commits >= 0),
        rollbacks bigint NOT NULL CHECK (rollbacks >= 0),
        PRIMARY KEY (installation_id,slot)
    );

    CREATE FUNCTION tenancy.ingest(text,bigint,bigint,bigint)
    RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    DECLARE
        source tenancy.installation%ROWTYPE;
        current_seconds bigint := floor(extract(epoch FROM statement_timestamp()));
    BEGIN
        SELECT * INTO source FROM tenancy.installation
          WHERE token_hash=$1 AND revoked_at IS NULL FOR UPDATE;
        IF NOT FOUND THEN RETURN 401; END IF;
        IF $2 < current_seconds-60 OR $2 > current_seconds+5 OR $2 % 15 <> 0
            THEN RETURN 422; END IF;
        IF $2 <= source.last_slot THEN RETURN 409; END IF;

        INSERT INTO tenancy.counter_sample VALUES (source.id,$2,$3,$4);
        UPDATE tenancy.installation SET last_slot=$2 WHERE id=source.id;
        DELETE FROM tenancy.counter_sample WHERE installation_id=source.id AND slot IN (
            SELECT slot FROM tenancy.counter_sample WHERE installation_id=source.id
            AND slot < current_seconds-604800 ORDER BY slot LIMIT 1000
        );
        RETURN 201;
    END
    $$;

    CREATE FUNCTION tenancy.latest(text)
    RETURNS TABLE(installation_id uuid,slot bigint,commits bigint,rollbacks bigint)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
        SELECT i.id,s.slot,s.commits,s.rollbacks
        FROM tenancy.identity($1) AS owner
        JOIN tenancy.installation i ON i.organization_id=owner.organization_id
        JOIN tenancy.counter_sample s ON s.installation_id=i.id AND s.slot=i.last_slot
        WHERE i.revoked_at IS NULL
          AND s.slot >= extract(epoch FROM now())-604800
        ORDER BY s.slot DESC,i.id LIMIT 100
    $$;
    REVOKE ALL ON tenancy.installation,tenancy.counter_sample FROM PUBLIC,workspace;
    REVOKE EXECUTE ON FUNCTION tenancy.ingest(text,bigint,bigint,bigint),tenancy.latest(text) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION tenancy.ingest(text,bigint,bigint,bigint),tenancy.latest(text) TO workspace;
    """)


def downgrade() -> None:
    raise RuntimeError("Removing agent history requires a data retention decision")
