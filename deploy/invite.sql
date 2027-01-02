-- Issue one owner code for a new Workspace. Run as migrator, after personal.sql.
-- Any earlier unused owner code is closed. Team invitations are untouched.
BEGIN;
SET LOCAL search_path=pg_catalog;
DO $$ BEGIN
 IF current_user <> 'migrator' OR session_user <> 'migrator' THEN
   RAISE EXCEPTION 'Expected the isolated migrator session';
 END IF;
END $$;
LOCK TABLE tenancy.invitation IN SHARE ROW EXCLUSIVE MODE;
UPDATE tenancy.invitation SET closed=clock_timestamp()
 WHERE organization_id IS NULL AND closed IS NULL;
INSERT INTO tenancy.invitation(digest) VALUES (:'owner');
COMMIT;
