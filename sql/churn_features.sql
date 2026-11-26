-- One row per customer active in the 365 days before :cutoff, using only data before :cutoff
WITH orders AS (
    SELECT i.customer_id,
           i.invoice_no,
           i.invoice_date,
           i.is_cancellation,
           SUM(l.quantity * l.unit_price) AS order_value,
           COUNT(DISTINCT l.stock_code) AS distinct_products
    FROM invoices AS i
    JOIN invoice_lines AS l ON l.invoice_no = i.invoice_no
    JOIN products AS p ON p.stock_code = l.stock_code
    WHERE i.customer_id IS NOT NULL AND p.is_merchandise = 1 AND i.invoice_date < :cutoff
    GROUP BY i.customer_id, i.invoice_no, i.invoice_date, i.is_cancellation
),
purchases AS (
    SELECT customer_id,
           julianday(:cutoff) - julianday(MAX(invoice_date)) AS recency_days,
           julianday(:cutoff) - julianday(MIN(invoice_date)) AS tenure_days,
           COUNT(*) AS orders,
           SUM(order_value) AS gross_value,
           AVG(order_value) AS avg_order_value,
           AVG(distinct_products) AS avg_products_per_order,
           SUM(CASE WHEN invoice_date >= date(:cutoff, '-90 days') THEN 1 ELSE 0 END) AS orders_last_90d,
           SUM(CASE WHEN invoice_date >= date(:cutoff, '-90 days') THEN order_value ELSE 0 END) AS value_last_90d,
           SUM(CASE WHEN invoice_date >= date(:cutoff, '-180 days') AND invoice_date < date(:cutoff, '-90 days')
                    THEN order_value ELSE 0 END) AS value_prev_90d
    FROM orders
    WHERE is_cancellation = 0
    GROUP BY customer_id
),
returns AS (
    SELECT customer_id, -SUM(order_value) AS returned_value
    FROM orders
    WHERE is_cancellation = 1
    GROUP BY customer_id
)
SELECT pu.customer_id,
       pu.recency_days,
       pu.tenure_days,
       pu.orders,
       pu.gross_value,
       pu.avg_order_value,
       pu.avg_products_per_order,
       pu.orders_last_90d,
       pu.value_last_90d,
       pu.value_prev_90d,
       COALESCE(r.returned_value, 0) / pu.gross_value AS return_ratio,
       CASE WHEN c.country = 'United Kingdom' THEN 1 ELSE 0 END AS is_uk
FROM purchases AS pu
JOIN customers AS c ON c.customer_id = pu.customer_id
LEFT JOIN returns AS r ON r.customer_id = pu.customer_id
WHERE pu.recency_days <= 365
ORDER BY pu.customer_id;
