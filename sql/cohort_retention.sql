-- Monthly acquisition cohorts: share of each cohort that buys again N months after its first purchase
WITH active_months AS (
    SELECT DISTINCT customer_id, strftime('%Y-%m', invoice_date) AS month
    FROM invoices
    WHERE customer_id IS NOT NULL AND is_cancellation = 0
),
cohorts AS (
    SELECT customer_id, MIN(month) AS cohort
    FROM active_months
    GROUP BY customer_id
),
activity AS (
    SELECT c.cohort,
           (CAST(substr(a.month, 1, 4) AS INTEGER) - CAST(substr(c.cohort, 1, 4) AS INTEGER)) * 12
             + CAST(substr(a.month, 6, 2) AS INTEGER) - CAST(substr(c.cohort, 6, 2) AS INTEGER) AS months_since_first,
           a.customer_id
    FROM active_months AS a
    JOIN cohorts AS c ON c.customer_id = a.customer_id
)
SELECT cohort,
       months_since_first,
       COUNT(*) AS customers,
       ROUND(1.0 * COUNT(*) / FIRST_VALUE(COUNT(*)) OVER (PARTITION BY cohort ORDER BY months_since_first), 4) AS retention
FROM activity
GROUP BY cohort, months_since_first
ORDER BY cohort, months_since_first;
