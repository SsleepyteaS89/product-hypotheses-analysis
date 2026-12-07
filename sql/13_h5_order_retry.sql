-- H5d: users with a failed order who later pay
WITH per AS (SELECT user_id, bool_or(status='failed') has_failed, bool_or(status='paid' AND trial='f') has_paid FROM orders GROUP BY user_id)
SELECT count(*) FILTER (WHERE has_failed) users_with_failed,
       count(*) FILTER (WHERE has_failed AND has_paid) failed_then_paid,
       round(100.0*count(*) FILTER (WHERE has_failed AND has_paid)/nullif(count(*) FILTER (WHERE has_failed),0),3) pct_failed_recover
FROM per;
