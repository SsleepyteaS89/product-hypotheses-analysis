-- H4b: incidents by platform + per-error platform split (android/ios/huawei/...)
SELECT platform, count(*) AS n_incidents FROM incidents GROUP BY platform ORDER BY n_incidents DESC;
-- per top error:
-- SELECT platform, count(*) FROM incidents WHERE message_norm = :name GROUP BY platform ORDER BY 2 DESC;
