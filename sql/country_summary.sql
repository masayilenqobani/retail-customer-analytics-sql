-- Customers and net revenue by country (customers with an ID only)
SELECT c.country,
       COUNT(DISTINCT c.customer_id) AS customers,
       ROUND(SUM(l.quantity * l.unit_price), 2) AS net_revenue,
       ROUND(100.0 * SUM(l.quantity * l.unit_price) / SUM(SUM(l.quantity * l.unit_price)) OVER (), 2) AS share_of_revenue_pct
FROM customers AS c
JOIN invoices AS i ON i.customer_id = c.customer_id
JOIN invoice_lines AS l ON l.invoice_no = i.invoice_no
JOIN products AS p ON p.stock_code = l.stock_code
WHERE p.is_merchandise = 1
GROUP BY c.country
ORDER BY net_revenue DESC;
