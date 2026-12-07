-- H3b: conversion before trial end. Trial duration = product_trial.duration_days (3 days).
WITH trial_days AS (SELECT COALESCE(max(duration_days::numeric),3) d FROM product_trial WHERE enabled IN ('t','true','1')),
trial_orders AS (
  SELECT user_id, min(created_at::timestamp) first_trial_order FROM orders WHERE trial='t' GROUP BY user_id
),
trial_start AS (
  SELECT v.user_id,
         least( COALESCE(t.first_trial_order, u.trial_used_at::timestamp, DATE '9999-12-31'),
                COALESCE(u.trial_used_at::timestamp, t.first_trial_order, DATE '9999-12-31') ) first_trial
  FROM v_trial_users v JOIN users u ON u.id=v.user_id LEFT JOIN trial_orders t ON t.user_id=v.user_id
),
first_pay AS (SELECT user_id, min(created_at::timestamp) first_payment FROM v_paid_orders GROUP BY user_id),
joined AS (
  SELECT ts.user_id, ts.first_trial, fp.first_payment
  FROM trial_start ts LEFT JOIN first_pay fp ON fp.user_id=ts.user_id
)
SELECT
  (SELECT count(*) FROM v_trial_users)                                AS trial_users_total,
  (SELECT d FROM trial_days)                                          AS trial_duration_days,
  count(*) FILTER (WHERE first_payment IS NOT NULL)                   AS trial_users_ever_paid_nontrial,
  round(100.0*count(*) FILTER (WHERE first_payment IS NOT NULL)/(SELECT count(*) FROM v_trial_users),4) AS pct_trial_ever_paid,
  count(*) FILTER (WHERE first_payment IS NOT NULL
                   AND date_diff('day', first_trial, first_payment) <= (SELECT d FROM trial_days)
                   AND first_payment >= first_trial)                  AS converted_before_trial_end,
  round(100.0*count(*) FILTER (WHERE first_payment IS NOT NULL
                   AND date_diff('day', first_trial, first_payment) <= (SELECT d FROM trial_days)
                   AND first_payment >= first_trial)/(SELECT count(*) FROM v_trial_users),4) AS pct_converted_before_trial_end,
  count(*) FILTER (WHERE first_payment IS NOT NULL AND first_payment >= first_trial
                   AND date_diff('day', first_trial, first_payment) <= 1) AS converted_within_1d,
  count(*) FILTER (WHERE first_payment IS NOT NULL AND first_payment >= first_trial
                   AND date_diff('day', first_trial, first_payment) <= 7) AS converted_within_7d
FROM joined;
