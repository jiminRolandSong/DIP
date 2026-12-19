"""Durable v2 events, isolated state and app inbox. No public schema changes."""

from alembic import op

revision = "t004"
down_revision = "t003"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE tenancy.stream (
      source uuid PRIMARY KEY REFERENCES tenancy.installation,
      revision uuid NOT NULL,
      first_seen timestamptz NOT NULL DEFAULT statement_timestamp(),
      beat_at timestamptz, beat jsonb, beats int NOT NULL DEFAULT 0,
      failures int NOT NULL DEFAULT 0, successes int NOT NULL DEFAULT 0,
      fresh_slot bigint, fresh_count int NOT NULL DEFAULT 0,
      enabled boolean NOT NULL DEFAULT true, threshold int NOT NULL DEFAULT 60,
      fail_limit int NOT NULL DEFAULT 3, muted_until timestamptz,
      policy_version int NOT NULL DEFAULT 1
    );
    CREATE TABLE tenancy.observation (
      source uuid REFERENCES tenancy.installation, revision uuid NOT NULL,
      event_id uuid NOT NULL, slot bigint NOT NULL, received timestamptz NOT NULL DEFAULT statement_timestamp(),
      payload jsonb NOT NULL, PRIMARY KEY(source,event_id), UNIQUE(source,slot)
    );
    CREATE INDEX observation_age ON tenancy.observation(received);
    CREATE TABLE tenancy.incident (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), source uuid NOT NULL REFERENCES tenancy.installation,
      revision uuid NOT NULL, rule text NOT NULL, version int NOT NULL,
      opened timestamptz NOT NULL DEFAULT statement_timestamp(), acknowledged timestamptz,
      closed timestamptz, outcome text, evidence jsonb NOT NULL
    );
    CREATE UNIQUE INDEX one_open ON tenancy.incident(source,rule) WHERE closed IS NULL;
    CREATE TABLE tenancy.notice (
      incident uuid REFERENCES tenancy.incident ON DELETE CASCADE, transition text,
      created timestamptz NOT NULL DEFAULT statement_timestamp(), delivered timestamptz,
      cancelled boolean NOT NULL DEFAULT false, PRIMARY KEY(incident,transition)
    );
    CREATE TABLE tenancy.policy_log (
      source uuid REFERENCES tenancy.installation, changed timestamptz DEFAULT statement_timestamp(),
      revision uuid NOT NULL, settings jsonb NOT NULL
    );

    CREATE FUNCTION tenancy.retire_stream() RETURNS trigger LANGUAGE plpgsql
    SECURITY DEFINER SET search_path=pg_catalog AS $$
    BEGIN
      DELETE FROM tenancy.stream WHERE source=NEW.id;
      UPDATE tenancy.incident SET closed=now(),outcome='retired'
        WHERE source=NEW.id AND closed IS NULL;
      UPDATE tenancy.notice SET cancelled=true WHERE delivered IS NULL AND
        incident IN (SELECT id FROM tenancy.incident WHERE source=NEW.id);
      INSERT INTO tenancy.policy_log(source,revision,settings)
        VALUES(NEW.id,OLD.revision,jsonb_build_object('retired',true));
      RETURN NEW;
    END $$;
    CREATE TRIGGER lifecycle AFTER UPDATE OF revision,revoked_at ON tenancy.installation
      FOR EACH ROW EXECUTE FUNCTION tenancy.retire_stream();

    ALTER FUNCTION tenancy.ingest(text,bigint,bigint,bigint) RENAME TO legacy_ingest;
    REVOKE EXECUTE ON FUNCTION tenancy.legacy_ingest(text,bigint,bigint,bigint) FROM workspace;
    CREATE FUNCTION tenancy.ingest(text,bigint,bigint,bigint) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE sid uuid;
    BEGIN
      SELECT id INTO sid FROM tenancy.installation WHERE token_hash=$1 AND revoked_at IS NULL FOR UPDATE;
      IF NOT FOUND THEN RETURN 401; END IF;
      IF EXISTS(SELECT FROM tenancy.stream WHERE source=sid) THEN RETURN 409; END IF;
      RETURN tenancy.legacy_ingest($1,$2,$3,$4);
    END $$;

    CREATE FUNCTION tenancy.push(text,boolean,jsonb) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE
      i tenancy.installation%ROWTYPE;
      s tenancy.stream%ROWTYPE;
      ts timestamptz := statement_timestamp();
      observed bigint := ($3->>'observed')::bigint;
      age numeric := extract(epoch FROM ts)-observed;
      bucket bigint := observed/15*15;
      prior jsonb;
      next_poll boolean;
      ok boolean := $3->>'status'='available';
    BEGIN
      SELECT * INTO i FROM tenancy.installation WHERE token_hash=$1 AND revoked_at IS NULL FOR UPDATE;
      IF NOT FOUND THEN RETURN 401; END IF;
      IF NOT $2 THEN
        SELECT payload INTO prior FROM tenancy.observation
          WHERE source=i.id AND revision=i.revision AND event_id=($3->>'event_id')::uuid;
        IF FOUND THEN RETURN CASE WHEN prior=$3 THEN 200 ELSE 409 END; END IF;
      END IF;
      IF age < -5 OR age > (CASE WHEN $2 THEN 20 ELSE 3600 END) THEN RETURN 422; END IF;
      SELECT * INTO s FROM tenancy.stream WHERE source=i.id FOR UPDATE;
      IF $2 THEN
        IF ($3->>'sequence')::bigint <= (s.beat->>'sequence')::bigint
          OR ($3->>'poll')::bigint < (s.beat->>'poll')::bigint AND $3->>'status'<>'starting'
          OR observed <= (s.beat->>'observed')::bigint THEN RETURN 409; END IF;
        next_poll := $3->>'status'<>'starting' AND ($3->>'poll') IS DISTINCT FROM (s.beat->>'poll');
        IF s.source IS NULL THEN
          INSERT INTO tenancy.stream(source,revision) VALUES(i.id,i.revision);
        END IF;
        UPDATE tenancy.stream SET beat=$3,beat_at=ts,
          beats=CASE WHEN ts-beat_at<=interval '30 seconds' THEN least(beats+1,2) ELSE 1 END,
          successes=CASE WHEN NOT next_poll THEN successes WHEN ok THEN least(successes+1,2) ELSE 0 END,
          failures=CASE WHEN NOT next_poll THEN failures WHEN ok THEN 0 ELSE least(failures+1,100) END
          WHERE source=i.id;
        RETURN 201;
      END IF;
      IF s.source IS NULL OR s.beat_at IS NULL THEN RETURN 428; END IF;
      IF bucket <= i.previous_slot THEN RETURN 409; END IF;
      INSERT INTO tenancy.observation(source,revision,event_id,slot,payload)
        VALUES(i.id,i.revision,($3->>'event_id')::uuid,bucket,$3) ON CONFLICT DO NOTHING;
      IF NOT FOUND THEN RETURN 409; END IF;
      IF ok AND (i.last_slot IS NULL OR bucket>i.last_slot) THEN
        INSERT INTO tenancy.counter_sample VALUES (i.id,bucket,($3->>'commits')::bigint,($3->>'rollbacks')::bigint);
        UPDATE tenancy.installation SET last_slot=bucket WHERE id=i.id;
        IF age<=20 AND abs(($3->>'target_time')::numeric-observed)<=5 THEN
          UPDATE tenancy.stream SET fresh_count=CASE WHEN bucket=fresh_slot+15 THEN 2 ELSE 1 END,
            fresh_slot=bucket WHERE source=i.id;
        END IF;
      END IF;
      RETURN 201;
    END $$;

    CREATE FUNCTION tenancy.series(text,uuid,bigint,bigint) RETURNS jsonb
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
      SELECT coalesce((SELECT jsonb_agg(to_jsonb(p) ORDER BY p.slot) FROM (
        SELECT slot,received,payload FROM tenancy.observation
          WHERE source=i.id AND revision=i.revision AND slot >= $3 AND slot < $4
          AND slot>=extract(epoch FROM now())-604800 ORDER BY slot LIMIT 501
      ) p),'[]'::jsonb)
      FROM tenancy.identity($1) owner JOIN tenancy.installation i ON i.organization_id=owner.organization_id
      WHERE i.id=$2 AND i.revoked_at IS NULL AND $4-$3 BETWEEN 1 AND 86400
    $$;
    """)
    op.execute("""
    CREATE FUNCTION tenancy.evaluate() RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE
      s tenancy.stream%ROWTYPE;
      ts timestamptz := statement_timestamp();
      silent boolean;
      condition boolean;
      recovered boolean;
      rule_name text;
      ticket uuid;
      paused boolean;
    BEGIN
      IF NOT pg_try_advisory_xact_lock(170017) THEN RETURN; END IF;
      FOR s IN SELECT * FROM tenancy.stream ORDER BY source FOR UPDATE SKIP LOCKED LOOP
        silent := ts-s.beat_at >= make_interval(secs=>s.threshold);
        paused := coalesce(s.muted_until>ts,false);
        FOREACH rule_name IN ARRAY ARRAY['signal','observation','delivery'] LOOP
          IF rule_name='signal' THEN
            condition:=silent;
            recovered:=NOT silent AND s.beats>=2;
          ELSIF silent OR s.beats<2 THEN
            CONTINUE;
          ELSIF rule_name='observation' THEN
            condition:=s.failures>=s.fail_limit;
            recovered:=s.successes>=2;
          ELSE
            IF s.failures>0 OR s.beat->>'status'<>'available' THEN CONTINUE; END IF;
            -- Delivery delay requires positive evidence of continued contact.
            -- Silence alone must never open a second incident.
            condition:=s.beat_at-coalesce(to_timestamp(s.fresh_slot),s.first_seen)>=make_interval(secs=>s.threshold);
            recovered:=NOT condition AND s.fresh_count>=2;
          END IF;
          IF NOT s.enabled THEN CONTINUE; END IF;
          IF condition THEN
            INSERT INTO tenancy.incident(source,revision,rule,version,evidence)
              VALUES(s.source,s.revision,rule_name,s.policy_version,
                jsonb_build_object('last_signal',s.beat_at,'last_sample',s.fresh_slot,
                 'reason',s.beat->>'status','failures',s.failures,'threshold',s.threshold,'limit',s.fail_limit))
              ON CONFLICT DO NOTHING;
            IF NOT paused THEN
              INSERT INTO tenancy.notice(incident,transition)
                SELECT id,'opened' FROM tenancy.incident
                WHERE source=s.source AND rule=rule_name AND closed IS NULL ON CONFLICT DO NOTHING;
            END IF;
          ELSIF recovered THEN
            UPDATE tenancy.incident SET closed=ts,outcome='recovered'
              WHERE source=s.source AND rule=rule_name AND closed IS NULL RETURNING id INTO ticket;
            IF FOUND AND NOT paused AND EXISTS(SELECT FROM tenancy.notice WHERE incident=ticket AND transition='opened') THEN
              INSERT INTO tenancy.notice(incident,transition) VALUES(ticket,'recovered') ON CONFLICT DO NOTHING;
            END IF;
          END IF;
        END LOOP;
      END LOOP;
      DELETE FROM tenancy.observation WHERE ctid IN
        (SELECT ctid FROM tenancy.observation WHERE received<ts-interval '7 days' LIMIT 1000);
      DELETE FROM tenancy.counter_sample WHERE ctid IN
        (SELECT ctid FROM tenancy.counter_sample WHERE slot<extract(epoch FROM ts)-604800 LIMIT 1000);
      DELETE FROM tenancy.incident WHERE closed<ts-interval '30 days';
      DELETE FROM tenancy.policy_log WHERE changed<ts-interval '30 days';
    END $$;

    CREATE FUNCTION tenancy.dispatch() RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
      UPDATE tenancy.notice SET delivered=statement_timestamp() WHERE ctid IN (
        SELECT n.ctid FROM tenancy.notice n JOIN tenancy.incident a ON a.id=n.incident
          JOIN tenancy.stream s ON s.source=a.source AND s.revision=a.revision
          WHERE n.delivered IS NULL AND NOT n.cancelled AND s.enabled
          AND (s.muted_until IS NULL OR s.muted_until<=now())
          ORDER BY n.created LIMIT 500 FOR UPDATE OF n SKIP LOCKED
      )
    $$;

    CREATE FUNCTION tenancy.alerts(text) RETURNS jsonb
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
    WITH owned AS (
      SELECT i.id,i.label,i.revision FROM tenancy.identity($1) o JOIN tenancy.installation i
        ON i.organization_id=o.organization_id WHERE i.revoked_at IS NULL
    )
    SELECT jsonb_build_object(
      'streams',coalesce((SELECT jsonb_object_agg(s.source,to_jsonb(s)) FROM tenancy.stream s
        JOIN owned ON owned.id=s.source),'{}'::jsonb),
      'incidents',coalesce((SELECT jsonb_agg(to_jsonb(r)) FROM (
        SELECT a.*,o.label FROM tenancy.incident a JOIN owned o ON o.id=a.source AND o.revision=a.revision
          ORDER BY a.closed IS NULL DESC,a.opened DESC LIMIT 400) r),'[]'::jsonb),
      'inbox',coalesce((SELECT jsonb_agg(to_jsonb(r)) FROM (
        SELECT n.incident,n.transition,n.delivered,a.rule,o.label FROM tenancy.notice n
        JOIN tenancy.incident a ON n.incident=a.id JOIN owned o ON o.id=a.source AND o.revision=a.revision
        WHERE n.delivered IS NOT NULL ORDER BY n.delivered DESC,n.created DESC LIMIT 100) r),'[]'::jsonb))
    $$;

    CREATE FUNCTION tenancy.configure(text,uuid,uuid,text,integer,integer,integer,uuid) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE updated tenancy.stream%ROWTYPE;
    BEGIN
      PERFORM i.id FROM tenancy.identity($1) o JOIN tenancy.installation i ON i.organization_id=o.organization_id
        WHERE i.id=$2 AND i.revision=$3 AND i.revoked_at IS NULL FOR UPDATE OF i;
      IF NOT FOUND THEN RETURN false; END IF;
      IF $4='ack' THEN
        UPDATE tenancy.incident SET acknowledged=now()
          WHERE source=$2 AND revision=$3 AND id=$8 AND closed IS NULL AND acknowledged IS NULL;
        RETURN FOUND;
      END IF;
      IF $4 NOT IN ('enable','disable','mute') OR $5 NOT BETWEEN 45 AND 3600 OR $6 NOT BETWEEN 2 AND 20
        THEN RETURN false; END IF;
      UPDATE tenancy.stream SET enabled=$4<>'disable',threshold=$5,fail_limit=$6,
        muted_until=CASE WHEN $4='mute' THEN now()+interval '1 hour' END,policy_version=policy_version+1
        WHERE source=$2 AND revision=$3 AND policy_version=$7 RETURNING * INTO updated;
      IF NOT FOUND THEN RETURN false; END IF;
      INSERT INTO tenancy.policy_log(source,revision,settings)
        VALUES($2,$3,jsonb_build_object('action',$4,'threshold',$5,'fail_limit',$6,'version',updated.policy_version));
      IF $4='disable' THEN
        UPDATE tenancy.incident SET closed=now(),outcome='disabled' WHERE source=$2 AND closed IS NULL;
        UPDATE tenancy.notice SET cancelled=true WHERE delivered IS NULL AND
          incident IN (SELECT id FROM tenancy.incident WHERE source=$2);
      END IF;
      RETURN true;
    END $$;

    REVOKE ALL ON tenancy.observation,tenancy.stream,tenancy.incident,tenancy.notice,tenancy.policy_log FROM PUBLIC,workspace;
    REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA tenancy FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION tenancy.ingest(text,bigint,bigint,bigint),tenancy.push(text,boolean,jsonb),
      tenancy.series(text,uuid,bigint,bigint),tenancy.alerts(text),tenancy.evaluate(),tenancy.dispatch(),
      tenancy.configure(text,uuid,uuid,text,integer,integer,integer,uuid) TO workspace;
    """)


def downgrade() -> None:
    raise RuntimeError("Removing telemetry and alerts requires a recovery decision")
