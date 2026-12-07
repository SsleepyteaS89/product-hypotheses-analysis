-- H3: path to payment. Per paying user: first free/trial date, first payment date, days_to_payment.
WITH trial_orders AS (
  SELECT user_id, min(created_at::timestamp) first_trial_order FROM orders WHERE trial='t' GROUP BY user_id
),
trial_start AS (
  SELECT v.user_id,
         least( COALESCE(t.first_trial_order, u.trial_used_at::timestamp, DATE '9999-12-31'),
                COALESCE(u.trial_used_at::timestamp, t.first_trial_order, DATE '9999-12-31') ) first_trial
  FROM v_trial_users v JOIN users u ON u.id=v.user_id LEFT JOIN trial_orders t ON t.user_id=v.user_id
),
first_pay AS (
  SELECT user_id, min(created_at::timestamp) first_payment FROM v_paid_orders GROUP BY user_id
),
regs AS (
  SELECT id user_id, created_at::timestamp registered_at FROM users
),
base AS (
  SELECT fp.user_id,
         r.registered_at,
         COALESCE(ts.first_trial, DATE '9999-12-31') first_trial,
         (ts.user_id IS NOT NULL) had_trial,
         fp.first_payment,
         least(r.registered_at, COALESCE(ts.first_trial, r.registered_at)) first_free_trial_date
  FROM first_pay fp
  JOIN regs r ON r.user_id=fp.user_id
  LEFT JOIN trial_start ts ON ts.user_id=fp.user_id
),
paying AS (
  SELECT *,
         date_diff('day', first_free_trial_date, first_payment) days_to_payment_from_first_free_trial,
         CASE WHEN had_trial THEN date_diff('day', first_trial, first_payment) END days_to_payment_from_trial_start,
         date_diff('day', registered_at, first_payment) days_to_payment_from_registration
  FROM base
)
SELECT
  count(*)                                                            AS paying_users_total,
  count(*) FILTER (WHERE NOT had_trial)                               AS paid_without_trial,
  round(100.0*count(*) FILTER (WHERE NOT had_trial)/count(*),4)       AS pct_paid_without_trial,
  count(*) FILTER (WHERE had_trial)                                   AS paid_after_trial,
  round(100.0*count(*) FILTER (WHERE had_trial)/count(*),4)           AS pct_paid_after_trial,
  round(median(days_to_payment_from_first_free_trial),4)              AS median_days_from_first_free_trial,
  round(avg(days_to_payment_from_first_free_trial),4)                 AS mean_days_from_first_free_trial,
  round(median(days_to_payment_from_registration),4)                  AS median_days_from_registration,
  round(avg(days_to_payment_from_registration),4)                     AS mean_days_from_registration,
  round(median(days_to_payment_from_trial_start) FILTER (WHERE had_trial),4) AS median_days_from_trial_start_trialusers,
  round(avg(days_to_payment_from_trial_start) FILTER (WHERE had_trial),4)    AS mean_days_from_trial_start_trialusers,
  round(median(days_to_payment_from_first_free_trial) FILTER (WHERE NOT had_trial),4) AS median_days_no_trial,
  round(avg(days_to_payment_from_first_free_trial) FILTER (WHERE NOT had_trial),4)    AS mean_days_no_trial,
  round(median(days_to_payment_from_first_free_trial) FILTER (WHERE had_trial),4)     AS median_days_after_trial,
  round(avg(days_to_payment_from_first_free_trial) FILTER (WHERE had_trial),4)        AS mean_days_after_trial
FROM paying;
