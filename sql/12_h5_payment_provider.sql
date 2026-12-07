-- H5c: order paid rate by payment provider
SELECT o.provider_id, pr.name, count(*) orders, count(*) FILTER (WHERE o.status='paid') paid,
       round(100.0*count(*) FILTER (WHERE o.status='paid')/count(*),2) paid_pct,
       count(*) FILTER (WHERE o.status='failed') failed, count(*) FILTER (WHERE o.status='pending') pending, pr.base_currency
FROM orders o LEFT JOIN payment_providers pr ON pr.id=o.provider_id
GROUP BY 1,2,8 ORDER BY orders DESC;
