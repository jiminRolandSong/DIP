\set ON_ERROR_STOP on
\i lab/demo_enroll.sql
\i deploy/demo_retention.sql
RESET ROLE;
BEGIN;
INSERT INTO tenancy.organization(name) VALUES ('unrelated') RETURNING id AS org2 \gset
INSERT INTO tenancy.installation(organization_id,label,token_hash)
VALUES (:'org2','foreign',repeat('d',64)) RETURNING id AS foreign_id \gset
INSERT INTO tenancy.observation VALUES
(:'foreign_id',gen_random_uuid(),gen_random_uuid(),15,now()-interval '8 days','{}');
INSERT INTO tenancy.installation(organization_id,label,token_hash)
VALUES (:'org','other',repeat('b',64)) RETURNING id AS other \gset
UPDATE tenancy.installation SET engine='postgresql';
UPDATE tenancy.demo_scope SET enrolled_at=now()-interval '10 days';
INSERT INTO tenancy.observation
SELECT source,revision,gen_random_uuid(),n*15,now()-interval '8 days','{}'
FROM tenancy.demo_scope s CROSS JOIN LATERAL (SELECT s.installation_id AS source) a
CROSS JOIN generate_series(1,1001) n;
INSERT INTO tenancy.observation VALUES
(:'other',gen_random_uuid(),gen_random_uuid(),15,now()-interval '8 days','{}'),
(:'agent',gen_random_uuid(),gen_random_uuid(),1002*15,now()-interval '8 days','{}'),
(:'agent',:'revision',gen_random_uuid(),1003*15,now()-interval '11 days','{}'),
(:'agent',:'revision',gen_random_uuid(),1004*15,now(),'{}');
UPDATE tenancy.observation SET payload='{"status":"available","commits":1,"rollbacks":0}';
INSERT INTO tenancy.counter_sample SELECT source,slot,1,0 FROM tenancy.observation;
UPDATE tenancy.counter_sample SET commits=2 WHERE slot=255;
INSERT INTO tenancy.counter_sample VALUES (:'agent',30000,1,0);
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
  ASSERT (SELECT count(*) FROM tenancy.observation)=5;
  ASSERT (SELECT count(*) FROM tenancy.counter_sample)=7;
  ASSERT (SELECT count(*) FROM tenancy.counter_sample WHERE slot IN (255,30000))=2;
  ASSERT NOT EXISTS (SELECT FROM tenancy.observation o LEFT JOIN tenancy.counter_sample c
    ON (c.installation_id,c.slot)=(o.source,o.slot) WHERE c.slot IS NULL);
  UPDATE tenancy.observation SET received=statement_timestamp()-interval '168 hours' WHERE slot=15060;
  ASSERT tenancy.prune_demo()=0;
  BEGIN
    UPDATE tenancy.installation SET revision=gen_random_uuid() WHERE label='demo';
    PERFORM tenancy.prune_demo();
    RAISE EXCEPTION 'rotated scope accepted';
  EXCEPTION WHEN no_data_found THEN NULL;
  END;
  UPDATE tenancy.installation SET revoked_at=now() WHERE label='demo';
  BEGIN
    PERFORM tenancy.prune_demo();
    RAISE EXCEPTION 'revoked scope accepted';
  EXCEPTION WHEN no_data_found THEN NULL;
  END;
END $$;
ROLLBACK;
