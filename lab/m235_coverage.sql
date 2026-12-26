-- Historical synthetic staging only. One anonymous row per stream revision.
-- UTC slot boundaries bracket the trial to the next 15-second grid point.
WITH samples AS (
 SELECT source,revision,slot,event_id,received,payload::jsonb p,
        extract(epoch FROM received) - (payload::jsonb->>'observed')::bigint lag_s
 FROM tenancy.observation
 WHERE slot >= extract(epoch FROM timestamptz '2026-12-25 11:28:30+00')
 AND slot < extract(epoch FROM timestamptz '2026-12-26 11:28:30+00')
), ordered AS (
 SELECT *,slot-lag(slot) OVER (PARTITION BY source,revision ORDER BY slot) step FROM samples
)
SELECT count(*) n,count(distinct slot) slots,count(distinct event_id) events,
 min(slot) first_slot,max(slot) last_slot,max(step) max_step,
 count(*) filter(where slot%15<>0) off_grid,count(distinct p->>'epoch') epochs,
 count(*) filter(where p->>'status' IS DISTINCT FROM 'available') unavailable,
 count(lag_s) timed,percentile_cont(array[0.5,0.95,0.99]) within group(order by lag_s) latency,
 max(lag_s) peak,avg(jsonb_array_length(p->'queries'->'groups')) groups_avg
FROM ordered GROUP BY source,revision;
