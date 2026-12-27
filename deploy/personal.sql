-- Optional invitation profile, after t007, before any signup. Run as migrator.
\set ON_ERROR_STOP on
\if :{?managed_workspace}
  \set expected_db postgres
\else
  \set expected_db telemetry
\endif
BEGIN;
SELECT set_config('dip.expected_db', :'expected_db', true);
SET LOCAL search_path=pg_catalog;
LOCK TABLE tenancy.account IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
 IF current_user <> 'migrator' OR current_database()<>current_setting('dip.expected_db')
   OR (SELECT version_num FROM tenancy.alembic_version) IS DISTINCT FROM 't007'
   OR EXISTS(SELECT FROM tenancy.organization) THEN
   RAISE EXCEPTION 'Expected an empty personal lab';
 END IF;
END $$;
ALTER TABLE tenancy.account DROP CONSTRAINT account_organization_id_key,
 ADD COLUMN member_role text NOT NULL DEFAULT 'owner' CHECK(member_role IN ('owner','viewer','disabled'));
CREATE UNIQUE INDEX one_owner ON tenancy.account(organization_id) WHERE member_role='owner';
CREATE TABLE tenancy.invitation(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 digest text UNIQUE NOT NULL CHECK(digest ~ '^[a-f0-9]{64}$'),
 organization_id uuid REFERENCES tenancy.organization,
 expires timestamptz NOT NULL DEFAULT now()+interval '24 hours',
 closed timestamptz
);
REVOKE ALL ON tenancy.invitation FROM PUBLIC,workspace;
INSERT INTO tenancy.invitation(digest) VALUES (:'bootstrap');
REVOKE EXECUTE ON FUNCTION tenancy.register(text,text,text) FROM workspace;

CREATE FUNCTION tenancy.redeem(text,text,text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE target uuid; uid uuid;
BEGIN
 UPDATE tenancy.invitation SET closed=clock_timestamp()
 WHERE digest=$1 AND closed IS NULL AND expires>clock_timestamp()
 RETURNING organization_id INTO target;
 IF NOT FOUND THEN RETURN NULL; END IF;
 IF target IS NULL THEN
   RETURN tenancy.register($2,$3,'My Workspace');
 END IF;
 INSERT INTO tenancy.account(handle,password_hash,organization_id,member_role)
 VALUES ($2,$3,target,'viewer') RETURNING id INTO uid;
 RETURN uid;
END $$;

CREATE OR REPLACE FUNCTION tenancy.identity(text)
RETURNS TABLE(handle text,organization_id uuid,organization text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT a.handle,o.id,o.name FROM tenancy.session s
 JOIN tenancy.account a ON a.id=s.account_id JOIN tenancy.organization o ON o.id=a.organization_id
 WHERE s.digest=$1 AND s.expires>now() AND a.member_role<>'disabled'
$$;
CREATE OR REPLACE FUNCTION tenancy.credentials(text)
RETURNS TABLE(id uuid,encoded text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT id,password_hash FROM tenancy.account WHERE handle=$1 AND member_role<>'disabled'
$$;
CREATE FUNCTION tenancy.owner_org(text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT a.organization_id FROM tenancy.identity($1) i JOIN tenancy.account a USING(handle)
 WHERE a.member_role='owner'
$$;
CREATE FUNCTION tenancy.team(text) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('members',coalesce((SELECT jsonb_agg(jsonb_build_object(
   'handle',handle,'role',member_role) ORDER BY handle) FROM tenancy.account
   WHERE organization_id=tenancy.owner_org($1) AND member_role<>'disabled'),'[]'),
 'pending',coalesce((SELECT jsonb_agg(jsonb_build_object('id',id,'expires',expires) ORDER BY expires)
 FROM tenancy.invitation WHERE organization_id=tenancy.owner_org($1)
 AND closed IS NULL AND expires>now()),'[]'))
$$;
CREATE FUNCTION tenancy.team_action(text,text,text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE target uuid;
BEGIN
 SELECT id INTO target FROM tenancy.organization WHERE id=tenancy.owner_org($1) FOR UPDATE;
 IF NOT FOUND THEN RETURN false; END IF;
 IF $2='invite' THEN
   IF (SELECT count(*) FROM tenancy.invitation WHERE organization_id=target
       AND closed IS NULL AND expires>now())>=10 THEN RETURN false; END IF;
   INSERT INTO tenancy.invitation(organization_id,digest) VALUES(target,$3);
 ELSIF $2='cancel' THEN
   UPDATE tenancy.invitation SET closed=now() WHERE organization_id=target AND id::text=$3 AND closed IS NULL;
 ELSIF $2='rename' THEN
   UPDATE tenancy.organization SET name=$3 WHERE id=target;
 ELSIF $2='disable' THEN
   UPDATE tenancy.account SET member_role='disabled'
   WHERE organization_id=target AND handle=$3 AND member_role='viewer';
 ELSE RETURN false;
 END IF;
 RETURN FOUND;
END $$;

ALTER FUNCTION tenancy.manage(text,text,text,uuid,uuid,text) RENAME TO owner_manage;
ALTER FUNCTION tenancy.configure(text,uuid,uuid,text,integer,integer,integer,uuid) RENAME TO owner_configure;
REVOKE EXECUTE ON FUNCTION tenancy.owner_manage(text,text,text,uuid,uuid,text),
 tenancy.owner_configure(text,uuid,uuid,text,integer,integer,integer,uuid) FROM workspace;
CREATE FUNCTION tenancy.manage(text,text,text,uuid,uuid,text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF tenancy.owner_org($1) IS NULL THEN RETURN NULL; END IF;
 RETURN tenancy.owner_manage($1,$2,$3,$4,$5,$6);
END $$;
CREATE FUNCTION tenancy.configure(text,uuid,uuid,text,integer,integer,integer,uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF tenancy.owner_org($1) IS NULL THEN RETURN false; END IF;
 RETURN tenancy.owner_configure($1,$2,$3,$4,$5,$6,$7,$8);
END $$;
-- Keep the original signal worker and its retention policy intact.
ALTER FUNCTION tenancy.evaluate() RENAME TO evaluate_signals;
REVOKE EXECUTE ON FUNCTION tenancy.evaluate_signals() FROM workspace;
CREATE FUNCTION tenancy.evaluate() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
 s tenancy.stream%ROWTYPE;
 ts timestamptz := statement_timestamp();
 blocked boolean;
 clear_pair boolean;
 ticket uuid;
 paused boolean;
BEGIN
 IF NOT pg_try_advisory_xact_lock(170017) THEN RETURN; END IF;
 PERFORM tenancy.evaluate_signals();
 FOR s IN SELECT * FROM tenancy.stream WHERE enabled AND beats>=2 AND failures=0
   AND beat->>'status'='available' AND ts-beat_at<interval '30 seconds'
   AND ts-to_timestamp(fresh_slot) BETWEEN interval '0 seconds' AND interval '40 seconds'
   ORDER BY source FOR UPDATE SKIP LOCKED LOOP
   -- Match the latest fresh sample, never count worker ticks as distinct evidence.
   WITH samples AS (
     SELECT slot,payload AS p,(payload#>>'{sessions,lock_waiters}')::int AS waits
     FROM tenancy.observation WHERE source=s.source AND revision=s.revision
       AND slot IN (s.fresh_slot,s.fresh_slot-15,s.fresh_slot-30)
       AND payload->>'status'='available' AND payload#>>'{sessions,visibility}'='database'
       AND abs((payload->>'target_time')::bigint-(payload->>'observed')::bigint)<=5
       AND extract(epoch FROM received)-(payload->>'observed')::bigint BETWEEN -5 AND 20
   ), pairs AS (
     SELECT a.slot,a.waits,b.waits AS prior FROM samples a JOIN samples b ON a.slot=b.slot+15
     WHERE a.p->>'epoch'=b.p->>'epoch' AND a.p->>'restart'=b.p->>'restart'
       AND a.p->>'reset' IS NOT DISTINCT FROM b.p->>'reset'
       AND (a.p->>'tick')::numeric-(b.p->>'tick')::numeric BETWEEN 10 AND 20
   )
   SELECT count(*)=2 AND bool_and(waits>0 AND prior>0),
          bool_or(slot=s.fresh_slot AND waits=0 AND prior=0)
   INTO blocked,clear_pair FROM pairs;
   paused := coalesce(s.muted_until>ts,false);
   IF blocked THEN
     INSERT INTO tenancy.incident(source,revision,rule,version,evidence)
       VALUES(s.source,s.revision,'contention',s.policy_version,jsonb_build_object(
         'reason','Lock waiters in three consecutive database-wide samples',
         'first_slot',s.fresh_slot-30)) ON CONFLICT DO NOTHING;
     IF NOT paused THEN
       INSERT INTO tenancy.notice(incident,transition)
         SELECT id,'opened' FROM tenancy.incident WHERE source=s.source AND revision=s.revision
           AND rule='contention' AND closed IS NULL ON CONFLICT DO NOTHING;
     END IF;
   ELSIF clear_pair THEN
     UPDATE tenancy.incident SET closed=ts,outcome='recovered'
       WHERE source=s.source AND revision=s.revision AND rule='contention' AND closed IS NULL
       RETURNING id INTO ticket;
     IF FOUND AND NOT paused AND EXISTS(
       SELECT FROM tenancy.notice WHERE incident=ticket AND transition='opened') THEN
       INSERT INTO tenancy.notice(incident,transition) VALUES(ticket,'recovered') ON CONFLICT DO NOTHING;
     END IF;
   END IF;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION tenancy.evaluate() TO workspace;
-- Aggregate inside the authorized revision. No sample bodies cross this boundary.
CREATE FUNCTION tenancy.weekly(text,uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 WITH owned AS (
   SELECT i.id,i.revision,i.label,
     (floor(extract(epoch FROM now())/15)::bigint+1)*15-604800 AS first_slot
   FROM tenancy.identity($1) a JOIN tenancy.installation i USING(organization_id)
   WHERE i.id=$2 AND i.revoked_at IS NULL
 ), samples AS (
   SELECT (slot-first_slot)/86400 AS day_no,count(*) AS samples,
     count(*) FILTER(WHERE payload->>'status'='available') AS available,
     max((payload#>>'{health,connections}')::int) AS connections,
     count(*) FILTER(WHERE payload#>>'{sessions,visibility}'='database') AS full_slots,
     count(*) FILTER(WHERE payload#>>'{sessions,visibility}'='database'
       AND (payload#>>'{sessions,lock_waiters}')::int>0) AS waiting
   FROM owned i JOIN tenancy.observation o ON o.source=i.id AND o.revision=i.revision
   WHERE slot>=first_slot AND slot<first_slot+604755 GROUP BY 1
 ), events AS (
   SELECT floor((extract(epoch FROM opened)-first_slot)/86400)::int AS day_no,
     count(*) AS incidents,count(*) FILTER(WHERE outcome='recovered') AS recovered
   FROM owned i JOIN tenancy.incident a ON a.source=i.id AND a.revision=i.revision
   WHERE opened>=to_timestamp(first_slot) AND opened<to_timestamp(first_slot+604755)
   GROUP BY 1
 )
 SELECT jsonb_build_object('label',i.label,'start',first_slot,'end',first_slot+604755,
   'days',(SELECT jsonb_agg(jsonb_build_object('samples',coalesce(s.samples,0),
    'available',coalesce(available,0),'connections',connections,
    'full_slots',coalesce(full_slots,0),'waiting',coalesce(waiting,0),
    'incidents',coalesce(incidents,0),'recovered',coalesce(recovered,0)) ORDER BY day_no)
   FROM generate_series(0,6) AS g(day_no)
   LEFT JOIN samples AS s USING(day_no) LEFT JOIN events USING(day_no))) FROM owned i
$$;
GRANT EXECUTE ON FUNCTION tenancy.weekly(text,uuid) TO workspace;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA tenancy FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenancy.redeem(text,text,text),tenancy.owner_org(text),tenancy.team(text),
 tenancy.team_action(text,text,text),tenancy.manage(text,text,text,uuid,uuid,text),
 tenancy.configure(text,uuid,uuid,text,integer,integer,integer,uuid) TO workspace;
\if :{?managed_workspace}
DO $$ BEGIN
 IF session_user <> 'migrator' OR NOT has_function_privilege(
    'receiver','tenancy.remote_push(text,boolean,jsonb)','EXECUTE') THEN
   RAISE EXCEPTION 'Expected an initialized managed store';
 END IF;
END $$;
REVOKE EXECUTE ON FUNCTION tenancy.push(text,boolean,jsonb),
 tenancy.ingest(text,bigint,bigint,bigint) FROM workspace;
\endif
COMMIT;
