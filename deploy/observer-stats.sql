-- Optional. Only the owner of this PostgreSQL server should run this, by choice.
-- Without it DIP still shows transactions, but no query groups, waits or sessions.
--
-- Risk: whoever holds the observer password can then read the SQL text and the
-- session details of every login on this server, not only in this database.
-- DIP reads identifiers, counts and times. It never reads or sends SQL text.
-- The grant gives no right to read tables, to write or to administer.
--
-- Undo at any time with: REVOKE pg_read_all_stats FROM observer;
\set ON_ERROR_STOP on
GRANT pg_read_all_stats TO observer WITH INHERIT TRUE, SET FALSE;
