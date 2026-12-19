"""Bind an installation to the first accepted engine across rotations."""

from alembic import op

revision = "t005"
down_revision = "t004"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE tenancy.installation ADD COLUMN engine text CHECK(engine IN ('postgresql','mysql'));
    UPDATE tenancy.installation i SET engine='postgresql' WHERE last_slot IS NOT NULL
      OR EXISTS(SELECT FROM tenancy.stream WHERE source=i.id);

    ALTER FUNCTION tenancy.push(text,boolean,jsonb) RENAME TO accept_event;
    ALTER FUNCTION tenancy.ingest(text,bigint,bigint,bigint) RENAME TO accept_counter;
    REVOKE EXECUTE ON FUNCTION tenancy.accept_event(text,boolean,jsonb),
      tenancy.accept_counter(text,bigint,bigint,bigint) FROM workspace;

    CREATE FUNCTION tenancy.push(text,boolean,jsonb) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE i tenancy.installation%ROWTYPE; result integer; vendor text := $3->>'engine';
    BEGIN
      SELECT * INTO i FROM tenancy.installation WHERE token_hash=$1 AND revoked_at IS NULL FOR UPDATE;
      IF NOT FOUND THEN RETURN 401; END IF;
      IF vendor IS NULL OR vendor NOT IN ('postgresql','mysql') THEN RETURN 422; END IF;
      IF i.engine <> vendor THEN RETURN 409; END IF;
      result := tenancy.accept_event($1,$2,$3);
      IF result=201 AND i.engine IS NULL THEN
        UPDATE tenancy.installation SET engine=vendor WHERE id=i.id;
      END IF;
      RETURN result;
    END $$;

    CREATE FUNCTION tenancy.ingest(text,bigint,bigint,bigint) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE i tenancy.installation%ROWTYPE; result integer;
    BEGIN
      SELECT * INTO i FROM tenancy.installation WHERE token_hash=$1 AND revoked_at IS NULL FOR UPDATE;
      IF NOT FOUND THEN RETURN 401; END IF;
      IF i.engine='mysql' THEN RETURN 409; END IF;
      result := tenancy.accept_counter($1,$2,$3,$4);
      IF result=201 AND i.engine IS NULL THEN
        UPDATE tenancy.installation SET engine='postgresql' WHERE id=i.id;
      END IF;
      RETURN result;
    END $$;
    REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA tenancy FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION tenancy.ingest(text,bigint,bigint,bigint),tenancy.push(text,boolean,jsonb) TO workspace;
    """)


def downgrade() -> None:
    raise RuntimeError("Engine bindings require an explicit recovery decision")
