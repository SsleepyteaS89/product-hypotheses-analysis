-- H5b: paying + trial rate by platform.
WITH d AS (SELECT user_id::text user_id, lower(brand) brand, lower(os) os FROM devices WHERE user_id IS NOT NULL AND user_id<>''),
user_platform AS (
  SELECT user_id,
    CASE
      WHEN max(CASE WHEN brand IN ('huawei','honor') THEN 1 ELSE 0 END)=1 THEN 'huawei'
      WHEN max(CASE WHEN os='ios' THEN 1 ELSE 0 END)=1 OR max(CASE WHEN brand='apple' THEN 1 ELSE 0 END)=1 THEN 'ios'
      WHEN max(CASE WHEN os LIKE '%android%' OR os='androidtv' THEN 1 ELSE 0 END)=1 THEN 'android'
      WHEN max(CASE WHEN os LIKE '%windows%' THEN 1 ELSE 0 END)=1 THEN 'windows'
      WHEN max(CASE WHEN os LIKE '%macos%' OR os LIKE '%mac os%' THEN 1 ELSE 0 END)=1 THEN 'macos'
      ELSE 'unknown' END platform
  FROM d GROUP BY user_id),
paid AS (SELECT user_id::text user_id FROM v_paying_users),
trial AS (SELECT user_id::text user_id FROM v_trial_users)
SELECT up.platform, count(*) users,
       count(*) FILTER (WHERE p.user_id IS NOT NULL) paying,
       round(100.0*count(*) FILTER (WHERE p.user_id IS NOT NULL)/count(*),4) paying_pct,
       round(100.0*count(*) FILTER (WHERE t.user_id IS NOT NULL)/count(*),4) trial_pct
FROM (SELECT id::text user_id FROM users) u
LEFT JOIN user_platform up ON up.user_id=u.user_id
LEFT JOIN paid p ON p.user_id=u.user_id
LEFT JOIN trial t ON t.user_id=u.user_id
GROUP BY up.platform ORDER BY users DESC;
