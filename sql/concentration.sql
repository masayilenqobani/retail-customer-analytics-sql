-- Revenue concentration: cumulative share of net revenue by customer rank (Pareto / Lorenz curve)
WITH customer_value AS (
    SELECT i.customer_id, SUM(l.quantity * l.unit_price) AS net_revenue
    FROM invoices AS i
    JOIN invoice_lines AS l ON l.invoice_no = i.invoice_no
    JOIN products AS p ON p.stock_code = l.stock_code
    WHERE i.customer_id IS NOT NULL AND p.is_merchandise = 1
    GROUP BY i.customer_id
    HAVING SUM(l.quantity * l.unit_price) > 0
),
ranked AS (
    SELECT customer_id,
           net_revenue,
           ROW_NUMBER() OVER (ORDER BY net_revenue DESC) AS customer_rank,
           COUNT(*) OVER () AS customers,
           SUM(net_revenue) OVER (ORDER BY net_revenue DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_revenue,
           SUM(net_revenue) OVER () AS total_revenue
    FROM customer_value
)
SELECT customer_rank,
       ROUND(1.0 * customer_rank / customers, 5) AS share_of_customers,
       ROUND(cumulative_revenue / total_revenue, 5) AS share_of_revenue
FROM ranked
ORDER BY customer_rank;
