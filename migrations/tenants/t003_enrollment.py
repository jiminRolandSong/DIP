"""Owner-scoped installation lifecycle, preserving t002 samples and replay state."""

from alembic import op

revision = "t003"
down_revision = "t002"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE tenancy.installation
        ADD COLUMN label text,
        ADD COLUMN revision uuid NOT NULL DEFAULT gen_random_uuid(),
        ADD COLUMN previous_slot bigint;
    UPDATE tenancy.installation SET label='pg-' || id::text;
    ALTER TABLE tenancy.installation ALTER COLUMN label SET NOT NULL,
        ADD CHECK (label ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$');
    CREATE UNIQUE INDEX active_label ON tenancy.installation (organization_id,lower(label))
        WHERE revoked_at IS NULL;

    CREATE FUNCTION tenancy.manage(text,text,text,uuid,uuid,text)
    RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    DECLARE
        owner_id uuid;
        result uuid;
    BEGIN
        SELECT o.id INTO owner_id FROM tenancy.identity($1) s
          JOIN tenancy.organization o ON o.id=s.organization_id FOR UPDATE OF o;
        IF NOT FOUND THEN RETURN NULL; END IF;
        IF $2='register' THEN
            IF (SELECT count(*) FROM tenancy.installation
                WHERE organization_id=owner_id AND revoked_at IS NULL) >= 100
                THEN RETURN NULL; END IF;
            INSERT INTO tenancy.installation(organization_id,label,token_hash)
              VALUES (owner_id,$3,$6) ON CONFLICT DO NOTHING RETURNING id INTO result;
        ELSIF $2='rotate' THEN
            UPDATE tenancy.installation SET token_hash=$6,revision=gen_random_uuid(),
                previous_slot=last_slot
              WHERE organization_id=owner_id AND id=$4 AND revision=$5 AND revoked_at IS NULL
              RETURNING id INTO result;
        ELSIF $2='revoke' THEN
            UPDATE tenancy.installation SET revoked_at=now()
              WHERE organization_id=owner_id AND id=$4 AND revision=$5 AND revoked_at IS NULL
              RETURNING id INTO result;
        END IF;
        RETURN result;
    END
    $$;

    CREATE FUNCTION tenancy.inventory(text)
    RETURNS TABLE(id uuid,label text,revision uuid,slot bigint,commits bigint,rollbacks bigint)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
        SELECT i.id,i.label,i.revision,s.slot,s.commits,s.rollbacks
        FROM tenancy.identity($1) owner
        JOIN tenancy.installation i ON i.organization_id=owner.organization_id
        LEFT JOIN tenancy.counter_sample s ON s.installation_id=i.id AND s.slot=i.last_slot
          AND s.slot IS DISTINCT FROM i.previous_slot
          AND s.slot >= extract(epoch FROM now())-604800
        WHERE i.revoked_at IS NULL ORDER BY lower(i.label)
    $$;
    CREATE OR REPLACE FUNCTION tenancy.latest(text)
    RETURNS TABLE(installation_id uuid,slot bigint,commits bigint,rollbacks bigint)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
        SELECT i.id,i.slot,i.commits,i.rollbacks FROM tenancy.inventory($1) i
        WHERE i.slot IS NOT NULL ORDER BY i.slot DESC,i.id LIMIT 100
    $$;
    REVOKE EXECUTE ON FUNCTION tenancy.manage(text,text,text,uuid,uuid,text),
        tenancy.inventory(text) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION tenancy.manage(text,text,text,uuid,uuid,text),
        tenancy.inventory(text) TO workspace;
    """)


def downgrade() -> None:
    raise RuntimeError(
        "Removing enrollment metadata requires an explicit recovery plan"
    )
