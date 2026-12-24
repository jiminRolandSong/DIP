"""Bounded retention for a separately authorized maintenance job."""

from alembic import op

revision = "t007"
down_revision = "t006"


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION tenancy.prune(days integer)
    RETURNS TABLE(observations integer, counters integer)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE cutoff timestamptz;
    BEGIN
      IF days IS NULL OR days NOT BETWEEN 3 AND 7 THEN
        RAISE EXCEPTION 'Retention must be between three and seven days';
      END IF;
      cutoff := statement_timestamp() - days * interval '24 hours';
      DELETE FROM tenancy.observation WHERE ctid IN (
        SELECT ctid FROM tenancy.observation WHERE received < cutoff
        ORDER BY received LIMIT 1000 FOR UPDATE SKIP LOCKED);
      GET DIAGNOSTICS observations = ROW_COUNT;
      DELETE FROM tenancy.counter_sample WHERE ctid IN (
        SELECT ctid FROM tenancy.counter_sample WHERE slot < extract(epoch FROM cutoff)
        ORDER BY slot LIMIT 1000 FOR UPDATE SKIP LOCKED);
      GET DIAGNOSTICS counters = ROW_COUNT;
      RETURN NEXT;
    END $$;
    REVOKE ALL ON FUNCTION tenancy.prune(integer) FROM PUBLIC,workspace;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION tenancy.prune(integer)")
