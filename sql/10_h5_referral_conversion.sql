-- H5a: referred users conversion vs baseline
WITH ref AS (
  SELECT DISTINCT uid FROM (
    SELECT referal_user_id::text uid FROM referral_code_used WHERE referal_user_id IS NOT NULL AND referal_user_id<>''
    UNION SELECT referal_id::text FROM referral_history WHERE referal_id IS NOT NULL AND referal_id<>'') ),
paid AS (SELECT user_id::text user_id FROM v_paying_users)
SELECT (SELECT count(*) FROM users) total_users,
       round(100.0*(SELECT count(*) FROM users u WHERE u.id::text IN (SELECT user_id FROM paid))/(SELECT count(*) FROM users),4) baseline_paying_pct,
       (SELECT count(*) FROM ref) referred_total,
       (SELECT count(*) FROM ref r WHERE r.uid IN (SELECT user_id FROM paid)) referred_paying,
       round(100.0*(SELECT count(*) FROM ref r WHERE r.uid IN (SELECT user_id FROM paid))/nullif((SELECT count(*) FROM ref),0),3) referred_paying_pct;
