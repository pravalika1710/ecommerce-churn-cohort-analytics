-- PostgreSQL: first completed-purchase cohort, observed zero versus future N/A.
WITH bounds AS (
 SELECT CASE WHEN MAX(order_date) = (date_trunc('month',MAX(order_date)) + interval '1 month - 1 day')::date
 THEN date_trunc('month',MAX(order_date))::date ELSE (date_trunc('month',MAX(order_date)) - interval '1 month')::date END last_complete
 FROM orders
), completed AS (
 SELECT customer_id,date_trunc('month',order_date)::date AS month FROM orders CROSS JOIN bounds
 WHERE status='completed' AND order_date < last_complete + interval '1 month'
), firsts AS (
 SELECT customer_id,MIN(month) AS cohort_month FROM completed GROUP BY customer_id
), sizes AS (
 SELECT cohort_month,COUNT(*) cohort_size FROM firsts GROUP BY cohort_month
), activity AS (
 SELECT f.cohort_month,c.month,COUNT(DISTINCT c.customer_id) active_customers
 FROM completed c JOIN firsts f USING(customer_id) GROUP BY 1,2
), grid AS (
 SELECT s.cohort_month,s.cohort_size,g.month::date AS month
 FROM sizes s CROSS JOIN bounds b CROSS JOIN LATERAL generate_series(s.cohort_month,b.last_complete,'1 month') g(month)
)
SELECT g.cohort_month,g.cohort_size,
 (12*(EXTRACT(YEAR FROM g.month)-EXTRACT(YEAR FROM g.cohort_month))+EXTRACT(MONTH FROM g.month)-EXTRACT(MONTH FROM g.cohort_month))::int AS months_since_first,
 COALESCE(a.active_customers,0) active_customers,
 ROUND(100.0*COALESCE(a.active_customers,0)/g.cohort_size,2) retention_pct
FROM grid g LEFT JOIN activity a USING(cohort_month,month)
ORDER BY 1,3;
