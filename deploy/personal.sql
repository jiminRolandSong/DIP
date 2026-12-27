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
