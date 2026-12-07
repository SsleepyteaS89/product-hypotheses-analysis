-- H4a: top app errors ([E]) normalized. Requires table `incidents`
-- (app_incidents.csv loaded; message_norm already id/num/timestamp-stripped by scan_app.py normalize()).
SELECT message_norm, count(*) AS freq, count(DISTINCT user_id) AS n_users, count(DISTINCT session) AS n_sessions
FROM incidents
WHERE message_norm IS NOT NULL AND message_norm <> ''
GROUP BY message_norm
ORDER BY freq DESC
LIMIT 25;
