-- H1 summary: share of devices with >1 account, no payments, trial+zero-paid.
WITH trial AS (SELECT user_id FROM v_trial_users),
     paid  AS (SELECT user_id FROM v_paying_users),
     acct AS (
       SELECT d.device_identifier, d.user_id,
              (t.user_id IS NOT NULL) AS had_trial,
              (p.user_id IS NOT NULL) AS paid
       FROM devices d
       LEFT JOIN trial t ON t.user_id=d.user_id
       LEFT JOIN paid  p ON p.user_id=d.user_id
       WHERE d.device_identifier IS NOT NULL AND d.device_identifier<>'' AND d.user_id IS NOT NULL
     ),
     per_device AS (
       SELECT device_identifier,
              count(DISTINCT user_id) n_accounts,
              count(DISTINCT CASE WHEN had_trial THEN user_id END) n_trial_accounts,
              count(DISTINCT CASE WHEN paid THEN user_id END) n_paid_accounts,
              count(DISTINCT CASE WHEN had_trial AND NOT paid THEN user_id END) n_trial_no_paid_accounts
       FROM acct GROUP BY device_identifier
     ),
     tot AS (SELECT count(*) n FROM per_device)
SELECT
  (SELECT n FROM tot)                                                                   AS total_devices_with_identifier,
  count(*) FILTER (WHERE n_accounts>1)                                                  AS devices_multi_account,
  round(100.0*count(*) FILTER (WHERE n_accounts>1)/(SELECT n FROM tot),4)              AS pct_devices_multi_account,
  count(*) FILTER (WHERE n_accounts>1 AND n_paid_accounts=0)                            AS devices_multi_account_no_paid,
  round(100.0*count(*) FILTER (WHERE n_accounts>1 AND n_paid_accounts=0)/(SELECT n FROM tot),4) AS pct_of_all_devices_multi_no_paid,
  round(100.0*count(*) FILTER (WHERE n_accounts>1 AND n_paid_accounts=0)
        /nullif(count(*) FILTER (WHERE n_accounts>1),0),4)                              AS pct_of_multiaccount_devices_no_paid,
  count(*) FILTER (WHERE n_accounts>1 AND n_trial_accounts>=1)                          AS devices_multi_account_with_trial,
  count(*) FILTER (WHERE n_accounts>1 AND n_trial_accounts>=1 AND n_paid_accounts=0)    AS devices_multi_account_trial_no_paid,
  round(100.0*count(*) FILTER (WHERE n_accounts>1 AND n_trial_accounts>=1 AND n_paid_accounts=0)/(SELECT n FROM tot),4) AS pct_of_all_devices_multi_trial_no_paid,
  round(100.0*count(*) FILTER (WHERE n_accounts>1 AND n_trial_accounts>=1 AND n_paid_accounts=0)
        /nullif(count(*) FILTER (WHERE n_accounts>1),0),4)                              AS pct_of_multiaccount_devices_trial_no_paid,
  sum(n_trial_no_paid_accounts)                                                         AS total_trial_no_paid_accounts
FROM per_device;
