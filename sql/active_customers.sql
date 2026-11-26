-- Customers who place at least one order in the :days days starting at :cutoff (the churn label window)
SELECT DISTINCT customer_id
FROM invoices
WHERE customer_id IS NOT NULL
  AND is_cancellation = 0
  AND invoice_date >= :cutoff
  AND invoice_date < date(:cutoff, '+' || :days || ' days');
