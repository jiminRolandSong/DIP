-- Run inside the installer and again after an isolated restore.
DO $guard$
DECLARE
    cleanup oid := 'dip_demo_cleanup'::regrole;
    owner_id oid := 'migrator'::regrole;
    ns oid := 'tenancy'::regnamespace;
    fn oid := 'tenancy.prune_demo()'::regprocedure;
BEGIN
    IF NOT EXISTS (
        SELECT FROM pg_roles WHERE oid=cleanup AND NOT
          (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR
           rolbypassrls OR rolinherit OR rolcanlogin)
    ) OR EXISTS (
        SELECT FROM pg_auth_members m WHERE cleanup IN (m.roleid,m.member)
          -- PostgreSQL 16+ records this grant for a non-superuser creator, who
          -- cannot revoke it. It gives neither SET nor INHERIT. Unknown fails.
          AND (m.roleid=cleanup AND m.admin_option
            AND NOT m.set_option AND NOT m.inherit_option
            AND EXISTS (SELECT FROM pg_roles WHERE oid=m.member
                        AND rolname='postgres' AND NOT rolsuper)
            AND EXISTS (SELECT FROM pg_roles WHERE oid=m.grantor AND rolsuper)
          ) IS NOT TRUE
    ) OR has_database_privilege(cleanup,current_database(),'CREATE')
      OR has_schema_privilege(cleanup,'public','CREATE')
      OR has_schema_privilege(cleanup,ns,'CREATE,USAGE WITH GRANT OPTION')
      OR NOT has_schema_privilege(cleanup,ns,'USAGE')
      OR EXISTS (
        SELECT FROM pg_class c WHERE relnamespace=ns AND (
          relowner=cleanup OR
          CASE WHEN relkind IN ('r','v','m','p','f') THEN
            has_any_column_privilege(cleanup,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
            OR EXISTS (
              SELECT FROM aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
              WHERE a.grantee IN (0,cleanup)
            )
          WHEN relkind='S' THEN has_sequence_privilege(cleanup,c.oid,'USAGE,SELECT,UPDATE')
          ELSE false END)
    ) OR EXISTS (
        SELECT FROM pg_proc p WHERE pronamespace=ns AND
          (proowner=cleanup OR has_function_privilege(cleanup,p.oid,'EXECUTE') <> (p.oid=fn))
    ) THEN
        RAISE EXCEPTION 'Unsafe cleanup role';
    END IF;
    IF NOT EXISTS (
        SELECT FROM pg_proc WHERE oid=fn AND proowner=owner_id AND prosecdef
          AND proconfig=ARRAY['search_path=pg_catalog']
    ) OR EXISTS (
        SELECT FROM pg_proc p, LATERAL aclexplode(p.proacl) a WHERE p.oid=fn
          AND a.grantee<>owner_id AND (a.grantee<>cleanup OR a.is_grantable)
    ) OR EXISTS (
        SELECT FROM pg_class c LEFT JOIN LATERAL aclexplode(c.relacl) a ON true
        WHERE c.oid='tenancy.demo_scope'::regclass
          AND (c.relowner<>owner_id OR a.grantee<>owner_id)
    ) OR EXISTS (
        SELECT FROM pg_attribute t, LATERAL aclexplode(t.attacl) a
        WHERE t.attrelid='tenancy.demo_scope'::regclass AND a.grantee<>owner_id
    ) THEN
        RAISE EXCEPTION 'Unsafe retention object ACL';
    END IF;
END $guard$;
