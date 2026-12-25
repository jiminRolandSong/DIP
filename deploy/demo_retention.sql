-- One-time psql installation as migrator before first synthetic delivery.
-- Bind the freshly enrolled organization, installation and revision.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '15s';
CREATE TABLE tenancy.demo_scope (
    singleton boolean PRIMARY KEY CHECK (singleton),
    organization_id uuid NOT NULL,
    installation_id uuid NOT NULL,
    revision uuid NOT NULL,
    enrolled_at timestamptz NOT NULL
);
REVOKE ALL ON tenancy.demo_scope FROM PUBLIC, workspace, receiver, dip_maintenance;
INSERT INTO tenancy.demo_scope VALUES
    (true, :'org'::uuid, :'agent'::uuid, :'revision'::uuid, clock_timestamp());
DO $$
BEGIN
    IF current_user <> 'migrator' OR
       (SELECT version_num FROM tenancy.alembic_version) IS DISTINCT FROM 't007'
       OR NOT EXISTS (
           SELECT FROM tenancy.demo_scope s JOIN tenancy.installation i
             ON (i.organization_id,i.id,i.revision) =
                (s.organization_id,s.installation_id,s.revision)
           WHERE i.revoked_at IS NULL AND i.engine IS NULL AND i.last_slot IS NULL
             AND NOT EXISTS (SELECT FROM tenancy.observation WHERE source=i.id)
             AND NOT EXISTS (SELECT FROM tenancy.counter_sample WHERE installation_id=i.id)
             AND NOT EXISTS (SELECT FROM tenancy.stream WHERE source=i.id)
           FOR UPDATE OF i
       ) THEN
        RAISE EXCEPTION 'Expected a fresh t007 demo installation';
    END IF;
END $$;

CREATE FUNCTION tenancy.prune_demo() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
    scope tenancy.demo_scope%ROWTYPE;
    removed integer;
BEGIN
    SELECT s.* INTO STRICT scope FROM tenancy.demo_scope s
    JOIN tenancy.installation i ON (i.organization_id,i.id,i.revision) =
        (s.organization_id,s.installation_id,s.revision)
    WHERE i.revoked_at IS NULL AND i.engine='postgresql'
    FOR UPDATE OF i;
    DELETE FROM tenancy.observation o
    WHERE (o.source,o.event_id) IN (
        SELECT source,event_id FROM tenancy.observation
        WHERE source=scope.installation_id AND revision=scope.revision
          AND received >= scope.enrolled_at
          AND received < statement_timestamp() - interval '168 hours'
        ORDER BY received,event_id LIMIT 1000 FOR UPDATE
    );
    GET DIAGNOSTICS removed = ROW_COUNT;
    RETURN removed;
END $$;
REVOKE ALL ON FUNCTION tenancy.prune_demo() FROM PUBLIC, workspace, receiver, dip_maintenance;
GRANT USAGE ON SCHEMA tenancy TO dip_demo_cleanup;
GRANT EXECUTE ON FUNCTION tenancy.prune_demo() TO dip_demo_cleanup;
COMMIT;
