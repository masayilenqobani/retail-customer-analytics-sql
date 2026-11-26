-- Best-selling products by net sales (sales minus returns), with share of all net merchandise sales and return rate
WITH product_sales AS (
    SELECT p.stock_code,
           p.description,
           SUM(CASE WHEN i.is_cancellation = 0 THEN l.quantity ELSE 0 END) AS units_sold,
           SUM(CASE WHEN i.is_cancellation = 0 THEN l.quantity * l.unit_price ELSE 0 END) AS gross_sales,
           -SUM(CASE WHEN i.is_cancellation = 1 THEN l.quantity * l.unit_price ELSE 0 END) AS returns
    FROM invoice_lines AS l
    JOIN invoices AS i ON i.invoice_no = l.invoice_no
    JOIN products AS p ON p.stock_code = l.stock_code
    WHERE p.is_merchandise = 1
    GROUP BY p.stock_code, p.description
)
SELECT stock_code,
       description,
       units_sold,
       ROUND(gross_sales - returns, 2) AS net_sales,
       ROUND(100.0 * (gross_sales - returns) / SUM(gross_sales - returns) OVER (), 2) AS share_of_net_sales_pct,
       ROUND(100.0 * returns / gross_sales, 1) AS return_rate_pct
FROM product_sales
ORDER BY net_sales DESC
LIMIT 15;
