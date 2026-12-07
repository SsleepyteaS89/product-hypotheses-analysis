-- H1: repeated registrations for trial. Accounts per device (devices.device_identifier = install_id).
WITH trial AS (SELECT user_id FROM v_trial_users),
     paid  AS (SELECT user_id FROM v_paying_users),
     acct AS (
       SELECT d.device_identifier,
              d.user_id,
              (t.user_id IS NOT NULL) AS had_trial,
              (p.user_id IS NOT NULL) AS paid
       FROM devices d
       LEFT JOIN trial t ON t.user_id = d.user_id
       LEFT JOIN paid  p ON p.user_id = d.user_id
       WHERE d.device_identifier IS NOT NULL AND d.device_identifier <> ''
     ),
     per_device AS (
       SELECT device_identifier,
              count(DISTINCT user_id)                                  AS n_accounts,
              count(DISTINCT CASE WHEN had_trial THEN user_id END)     AS n_trial_accounts,
              count(DISTINCT CASE WHEN paid THEN user_id END)          AS n_paid_accounts,
              count(DISTINCT CASE WHEN had_trial AND NOT paid THEN user_id END) AS n_trial_no_paid_accounts
       FROM acct
       GROUP BY device_identifier
     )
SELECT n_accounts,
       count(*)                                                        AS n_devices,
       round(100.0*count(*)/sum(count(*)) OVER (), 4)                  AS pct_of_devices,
       sum(n_trial_accounts)                                           AS total_trial_accounts_on_devices,
       sum(n_paid_accounts)                                            AS total_paid_accounts_on_devices
FROM per_device
GROUP BY n_accounts
ORDER BY n_accounts;
