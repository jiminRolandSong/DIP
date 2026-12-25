-- Disposable t007 cluster only, as bootstrap superuser.
\set ON_ERROR_STOP on
CREATE ROLE dip_demo_cleanup NOLOGIN NOINHERIT;
SET ROLE migrator;
INSERT INTO tenancy.organization(name) VALUES ('synthetic') RETURNING id AS org \gset
INSERT INTO tenancy.installation(organization_id,label,token_hash)
VALUES (:'org','demo',repeat('a',64)) RETURNING id AS agent,revision \gset
INSERT INTO tenancy.installation(organization_id,label,token_hash)
VALUES (:'org','other',repeat('b',64)) RETURNING id AS other \gset
\i deploy/demo_retention.sql
RESET ROLE;
BEGIN;
UPDATE tenancy.installation SET engine='postgresql';
UPDATE tenancy.demo_scope SET enrolled_at=now()-interval '10 days';
INSERT INTO tenancy.observation
SELECT source,revision,gen_random_uuid(),n,now()-interval '8 days','{}'
FROM tenancy.demo_scope s CROSS JOIN LATERAL (SELECT s.installation_id AS source) a
CROSS JOIN generate_series(1,1001) n;
INSERT INTO tenancy.observation VALUES
(:'other',gen_random_uuid(),gen_random_uuid(),1,now()-interval '8 days','{}'),
(:'agent',gen_random_uuid(),gen_random_uuid(),1002,now()-interval '8 days','{}'),
(:'agent',:'revision',gen_random_uuid(),1003,now()-interval '11 days','{}'),
(:'agent',:'revision',gen_random_uuid(),1004,now(),'{}');
SET ROLE dip_demo_cleanup;
DO $$
BEGIN
  IF has_function_privilege('tenancy.prune(integer)','EXECUTE')
     OR has_function_privilege('workspace','tenancy.prune_demo()','EXECUTE')
     OR has_function_privilege('receiver','tenancy.prune_demo()','EXECUTE')
     OR has_table_privilege('tenancy.observation','SELECT,DELETE')
     OR has_table_privilege('tenancy.demo_scope','SELECT,UPDATE') THEN
    RAISE EXCEPTION 'excess privileges';
  END IF;
  ASSERT tenancy.prune_demo()=1000;
  ASSERT tenancy.prune_demo()=1;
  ASSERT tenancy.prune_demo()=0;
END $$;
RESET ROLE;
DO $$
BEGIN
  ASSERT (SELECT count(*) FROM tenancy.observation)=4;
  UPDATE tenancy.observation SET received=statement_timestamp()-interval '168 hours' WHERE slot=1004;
  ASSERT tenancy.prune_demo()=0;
  UPDATE tenancy.installation SET revoked_at=now() WHERE label='demo';
  BEGIN
    PERFORM tenancy.prune_demo();
    RAISE EXCEPTION 'revoked scope accepted';
  EXCEPTION WHEN no_data_found THEN NULL;
  END;
END $$;
ROLLBACK;
