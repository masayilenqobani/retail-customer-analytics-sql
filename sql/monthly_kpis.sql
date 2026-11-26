-- Monthly KPIs on merchandise lines: net revenue (sales minus returns), orders, active customers, average order value
WITH lines AS (
    SELECT strftime('%Y-%m', i.invoice_date) AS month,
           i.invoice_no,
           i.customer_id,
           i.is_cancellation,
           l.quantity * l.unit_price AS line_value
    FROM invoice_lines AS l
    JOIN invoices AS i ON i.invoice_no = l.invoice_no
    JOIN products AS p ON p.stock_code = l.stock_code
    WHERE p.is_merchandise = 1
)
SELECT month,
       ROUND(SUM(CASE WHEN is_cancellation = 0 THEN line_value ELSE 0 END), 2) AS gross_sales,
       ROUND(-SUM(CASE WHEN is_cancellation = 1 THEN line_value ELSE 0 END), 2) AS returns,
       ROUND(SUM(line_value), 2) AS net_revenue,
       COUNT(DISTINCT CASE WHEN is_cancellation = 0 THEN invoice_no END) AS orders,
       COUNT(DISTINCT CASE WHEN is_cancellation = 0 THEN customer_id END) AS active_customers,
       ROUND(SUM(CASE WHEN is_cancellation = 0 THEN line_value ELSE 0 END)
             / COUNT(DISTINCT CASE WHEN is_cancellation = 0 THEN invoice_no END), 2) AS avg_order_value
FROM lines
GROUP BY month
ORDER BY month;
