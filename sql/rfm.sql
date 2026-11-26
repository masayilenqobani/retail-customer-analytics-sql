-- Recency, frequency and monetary value per customer at a snapshot date, scored 1-5 with NTILE
WITH orders AS (
    SELECT i.customer_id,
           i.invoice_no,
           i.invoice_date,
           i.is_cancellation,
           SUM(l.quantity * l.unit_price) AS order_value
    FROM invoices AS i
    JOIN invoice_lines AS l ON l.invoice_no = i.invoice_no
    JOIN products AS p ON p.stock_code = l.stock_code
    WHERE i.customer_id IS NOT NULL AND p.is_merchandise = 1 AND i.invoice_date < :snapshot
    GROUP BY i.customer_id, i.invoice_no, i.invoice_date, i.is_cancellation
),
rfm AS (
    SELECT customer_id,
           CAST(julianday(:snapshot) - julianday(MAX(CASE WHEN is_cancellation = 0 THEN invoice_date END)) AS INTEGER) AS recency_days,
           SUM(CASE WHEN is_cancellation = 0 THEN 1 ELSE 0 END) AS frequency,
           ROUND(SUM(order_value), 2) AS monetary
    FROM orders
    GROUP BY customer_id
    HAVING SUM(CASE WHEN is_cancellation = 0 THEN 1 ELSE 0 END) > 0
)
SELECT customer_id,
       recency_days,
       frequency,
       monetary,
       NTILE(5) OVER (ORDER BY recency_days DESC, customer_id) AS r_score,
       NTILE(5) OVER (ORDER BY frequency, monetary, customer_id) AS f_score,
       NTILE(5) OVER (ORDER BY monetary, customer_id) AS m_score
FROM rfm
ORDER BY customer_id;
