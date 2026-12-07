-- H4c: actions in 30s before each incident vs session baseline. Requires tables `incidents`,`events`,`span`.
WITH inc AS (SELECT user_id, session, ts, row_number() OVER () inc_id FROM incidents WHERE message_norm = :name),
ev  AS (SELECT user_id, session, ts, tag FROM events WHERE level <> 'E'),
hits AS (
  SELECT i.inc_id, e.tag AS action
  FROM inc i JOIN ev e
    ON e.user_id=i.user_id AND e.session=i.session
   AND e.ts >= i.ts - INTERVAL 30 SECOND AND e.ts < i.ts
)
SELECT action,
       count(*) AS total_occurrences,
       count(DISTINCT inc_id) AS windows_with_action,
       round(100.0*count(DISTINCT inc_id)/ (SELECT count(*) FROM inc), 3) AS pct_incidents_with_action
FROM hits GROUP BY action ORDER BY windows_with_action DESC LIMIT 12;
