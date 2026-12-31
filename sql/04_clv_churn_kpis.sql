-- PostgreSQL: completed net sales, weighted AOV, observed repeat and inactivity.
WITH monthly AS (
 SELECT date_trunc('month',order_date)::date AS month,
 COUNT(*) AS attempted_orders,
 COUNT(*) FILTER (WHERE status='completed') AS completed_orders,
 COUNT(DISTINCT customer_id) FILTER(WHERE status='completed') AS active_buyers,
 COALESCE(SUM(order_amount) FILTER (WHERE status='completed'),0) AS net_sales
 FROM orders GROUP BY 1
), prev AS (
 SELECT *,LAG(net_sales) OVER(ORDER BY month) AS prev_sales FROM monthly
)
SELECT month,attempted_orders,completed_orders,active_buyers,ROUND(net_sales::numeric,2) net_sales,
 ROUND((net_sales/NULLIF(completed_orders,0))::numeric,2) AS aov,
 ROUND((net_sales/NULLIF(active_buyers,0))::numeric,2) AS arpu,
 ROUND((100.0*(net_sales-prev_sales)/NULLIF(prev_sales,0))::numeric,2) AS growth_pct
FROM prev ORDER BY month;

-- Snapshot: observed 90-day inactivity differs from future model label.
WITH ref AS (SELECT MAX(order_date) as_of FROM orders),
 buyers AS (
 SELECT customer_id,COUNT(DISTINCT order_id) n,SUM(order_amount) lifetime_sales,MAX(order_date) last_purchase
 FROM orders WHERE status='completed' GROUP BY customer_id
)
SELECT COUNT(*) eligible_buyers,AVG((n>=2)::int)::numeric(8,4) repeat_purchase_rate,
 AVG((as_of-last_purchase>=90)::int)::numeric(8,4) inactivity_90d_rate,
 ROUND(AVG(lifetime_sales)::numeric,2) observed_revenue_per_buyer
FROM buyers CROSS JOIN ref;
