-- Dedicated clusters only. Refuse existing DIP installations and unrelated databases.
DO $$
BEGIN
  IF current_setting('server_version_num')::integer / 10000 NOT IN (16,18)
     OR current_database() <> 'postgres'
     OR EXISTS (SELECT FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres')
     OR EXISTS (SELECT FROM pg_roles WHERE rolname IN ('observer','workload','runtime','migrator'))
  THEN
    RAISE EXCEPTION 'Expected a fresh dedicated PostgreSQL 16 or 18 cluster. Check destination and existing roles.';
  END IF;
END $$;
