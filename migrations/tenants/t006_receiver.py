"""Shared v2 ingress budget. Explicit operator grant to a dedicated login."""

from alembic import op

revision = "t006"
down_revision = "t005"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE tenancy.ingress_budget (
        organization_id uuid REFERENCES tenancy.organization,
        heartbeat boolean NOT NULL,
        minute bigint NOT NULL,
        used integer NOT NULL,
        PRIMARY KEY (organization_id,heartbeat)
    );
    REVOKE ALL ON tenancy.ingress_budget FROM PUBLIC,workspace;
    CREATE FUNCTION tenancy.remote_push(text,boolean,jsonb) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE
        owner_id uuid;
        bucket bigint := floor(extract(epoch FROM statement_timestamp())/60);
        ceiling integer := CASE WHEN $2 THEN 600 ELSE 1200 END;
    BEGIN
        SELECT organization_id INTO owner_id FROM tenancy.installation
        WHERE token_hash=$1 AND revoked_at IS NULL FOR UPDATE;
        IF NOT FOUND THEN RETURN 401; END IF;
        INSERT INTO tenancy.ingress_budget AS b VALUES(owner_id,$2,bucket,1)
        ON CONFLICT (organization_id,heartbeat) DO UPDATE SET
            used=CASE WHEN excluded.minute>b.minute THEN 1 ELSE b.used+1 END,
            minute=greatest(b.minute,excluded.minute)
        WHERE excluded.minute>b.minute OR b.used<ceiling;
        IF NOT FOUND THEN RETURN 429; END IF;
        RETURN tenancy.push($1,$2,$3);
    END $$;
    REVOKE ALL ON FUNCTION tenancy.remote_push(text,boolean,jsonb) FROM PUBLIC,workspace;
    """)


def downgrade() -> None:
    raise RuntimeError("Disable remote ingress before retiring quotas")
