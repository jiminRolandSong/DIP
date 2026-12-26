-- Upper bound only, without reset or ordering guards. Synthetic staging.
WITH points AS (
 SELECT source, revision, slot, g
 FROM tenancy.observation
 CROSS JOIN LATERAL jsonb_array_elements(payload->'queries'->'groups') g
 WHERE slot >= 1798198110 AND slot < 1798284510
), changes AS (
 SELECT slot, g, lag(g) OVER w prev, lag(slot) OVER w prior
 FROM points WINDOW w AS (PARTITION BY source,revision,g->>'group' ORDER BY slot)
)
SELECT count(*) points, count(*) FILTER (WHERE g=prev AND slot=prior+15
 AND slot%300<>0) candidate_repeats FROM changes;
