-- One transaction shape for every phase, so the same query groups stay comparable.
\set aid random(1, 100000 - :span)
\set id random(1, :keys)
BEGIN;
SELECT count(*) FROM pgbench_accounts WHERE aid BETWEEN :aid AND :aid + :span AND md5(aid::text) < '8';
UPDATE demo_row SET v = v + 1 WHERE id = :id;
\sleep :hold ms
END;
