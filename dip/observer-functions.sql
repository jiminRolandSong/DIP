-- Part 2. Lets the observer read statistics as numbers, never as SQL text.
--
-- It adds schema dip with three read-only functions and the role dip_stats, which
-- owns them and cannot log in. The observer may only execute these functions.
-- They return identifiers, counts, times and wait states. They never return SQL
-- text, user names, addresses or table data.
-- It also runs CREATE EXTENSION pg_stat_statements if the server has the library
-- loaded and this database does not have the extension yet.
-- Everything happens in one transaction. observer-remove.sql undoes it.
BEGIN;
SET LOCAL search_path = pg_catalog;
DO $$
DECLARE
  place name;
BEGIN
  IF to_regrole('observer') IS NULL THEN
    RAISE EXCEPTION 'Create the observer login first (part 1)';
  END IF;
  IF to_regrole('dip_stats') IS NULL THEN
    CREATE ROLE dip_stats NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
  ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='dip_stats'
                AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole
                     OR rolreplication OR rolbypassrls)) THEN
    RAISE EXCEPTION 'Role dip_stats exists with other rights. Review it first';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_auth_members WHERE member='dip_stats'::regrole
                 AND roleid='pg_read_all_stats'::regrole AND inherit_option) THEN
    GRANT pg_read_all_stats TO dip_stats WITH INHERIT TRUE, SET FALSE;
  END IF;
  -- Managed servers run this as an admin that is not a superuser. It needs SET on
  -- dip_stats once, to hand the functions over. Withdrawn at the end.
  IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user) THEN
    EXECUTE format('GRANT dip_stats TO %I WITH SET TRUE, INHERIT FALSE', current_user);
  END IF;
  IF NOT EXISTS (SELECT FROM pg_extension WHERE extname='pg_stat_statements')
     AND current_setting('pg_stat_statements.max', true) IS NOT NULL THEN
    CREATE EXTENSION pg_stat_statements SCHEMA public;
  END IF;
  SELECT n.nspname INTO place FROM pg_extension e
    JOIN pg_namespace n ON n.oid=e.extnamespace WHERE extname='pg_stat_statements';
  IF place IS NOT NULL AND NOT has_schema_privilege('dip_stats', place, 'USAGE') THEN
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO dip_stats', place);
  END IF;
END $$;

CREATE SCHEMA dip;

CREATE FUNCTION dip.activity_v1()
RETURNS TABLE (datid oid, datname name, pid integer, usesysid oid, backend_type text,
  state text, wait_event_type text, query_id bigint, query_start timestamptz, xact_start timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  SELECT a.datid, a.datname, a.pid, a.usesysid, a.backend_type, a.state,
         a.wait_event_type, a.query_id, a.query_start, a.xact_start
  FROM pg_catalog.pg_stat_activity a WHERE a.datname = pg_catalog.current_database()
$$;

-- The extension may arrive later or live in any schema, so look it up each time.
CREATE FUNCTION dip.statements_v1()
RETURNS TABLE (dbid oid, userid oid, queryid bigint, calls bigint, total_exec_time double precision)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  RETURN QUERY EXECUTE (
    SELECT format('SELECT s.dbid, s.userid, s.queryid, s.calls, s.total_exec_time
      FROM %I.pg_stat_statements(false) s
      WHERE s.toplevel AND s.queryid IS NOT NULL
        AND s.dbid = (SELECT oid FROM pg_catalog.pg_database WHERE datname = pg_catalog.current_database())
        AND s.userid <> (SELECT oid FROM pg_catalog.pg_roles WHERE rolname = session_user)
      ORDER BY s.total_exec_time DESC, s.userid, s.queryid LIMIT 101', n.nspname)
    FROM pg_catalog.pg_extension e JOIN pg_catalog.pg_namespace n ON n.oid = e.extnamespace
    WHERE e.extname = 'pg_stat_statements');
END $$;

CREATE FUNCTION dip.statements_info_v1()
RETURNS TABLE (dealloc bigint, stats_reset timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  RETURN QUERY EXECUTE (
    SELECT format('SELECT i.dealloc, i.stats_reset FROM %I.pg_stat_statements_info i', n.nspname)
    FROM pg_catalog.pg_extension e JOIN pg_catalog.pg_namespace n ON n.oid = e.extnamespace
    WHERE e.extname = 'pg_stat_statements');
END $$;

REVOKE ALL ON FUNCTION dip.activity_v1(), dip.statements_v1(), dip.statements_info_v1() FROM PUBLIC;
GRANT USAGE ON SCHEMA dip TO observer;
GRANT EXECUTE ON FUNCTION dip.activity_v1(), dip.statements_v1(), dip.statements_info_v1() TO observer;
-- The owner needs CREATE only while it receives the functions.
GRANT USAGE, CREATE ON SCHEMA dip TO dip_stats;
ALTER FUNCTION dip.activity_v1() OWNER TO dip_stats;
ALTER FUNCTION dip.statements_v1() OWNER TO dip_stats;
ALTER FUNCTION dip.statements_info_v1() OWNER TO dip_stats;
REVOKE CREATE ON SCHEMA dip FROM dip_stats;
DO $$
BEGIN
  IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user) THEN
    EXECUTE format('REVOKE dip_stats FROM %I GRANTED BY %I', current_user, current_user);
  END IF;
END $$;
COMMIT;
