-- H2 NOTE: no byte-level traffic exists in this dump. This computes an honest PROXY:
-- number of VPN connection events (user_connection_logs) per user-day / per user-month,
-- FREE users only (not paying, not trial). Percentiles labelled as event-count proxy, NOT bytes.
WITH free AS (SELECT user_id FROM v_free_users),
events AS (
  SELECT user_id, created_at::timestamp ts
  FROM user_connection_logs
  WHERE user_id::text IN (SELECT user_id::text FROM free)
),
daily AS (
  SELECT user_id, ts::date d, count(*) ev FROM events GROUP BY 1,2
),
monthly AS (
  SELECT user_id, date_trunc('month', ts) m, count(*) ev FROM events GROUP BY 1,2
),
daily_stats AS (
  SELECT 'daily_events_per_user_day' scope,
         count(*) n_rows,
         round(median(ev),4) median, round(quantile_cont(ev,0.9),4) p90,
         round(quantile_cont(ev,0.95),4) p95, round(quantile_cont(ev,0.99),4) p99,
         max(ev) max
  FROM daily
),
monthly_stats AS (
  SELECT 'monthly_events_per_user_month' scope,
         count(*) n_rows,
         round(median(ev),4) median, round(quantile_cont(ev,0.9),4) p90,
         round(quantile_cont(ev,0.95),4) p95, round(quantile_cont(ev,0.99),4) p99,
         max(ev) max
  FROM monthly
)
SELECT * FROM daily_stats UNION ALL SELECT * FROM monthly_stats;
