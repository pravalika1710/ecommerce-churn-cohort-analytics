-- RFM Segmentation using CTEs and tie-preserving rank window functions (PostgreSQL)

WITH reference_date AS (
    SELECT MAX(order_date) AS as_of_date
    FROM orders
),
customer_metrics AS (
    SELECT
        c.customer_id,
        c.region,
        c.acquisition_channel,
        c.tier,
        (r.as_of_date - MAX(o.order_date)) AS recency_days,
        COUNT(DISTINCT o.order_id) AS frequency,
        ROUND(SUM(o.order_amount)::numeric, 2) AS monetary
    FROM customers c
    JOIN orders o ON o.customer_id = c.customer_id
    CROSS JOIN reference_date r
    WHERE o.status = 'completed'
    GROUP BY c.customer_id, c.region, c.acquisition_channel, c.tier, r.as_of_date
),
rfm_scores AS (
    SELECT
        *,
        CEIL(5.0*RANK() OVER (ORDER BY recency_days DESC)/COUNT(*) OVER ())::int AS r_score,
        CEIL(5.0*RANK() OVER (ORDER BY frequency ASC)/COUNT(*) OVER ())::int AS f_score,
        CEIL(5.0*RANK() OVER (ORDER BY monetary ASC)/COUNT(*) OVER ())::int AS m_score
    FROM customer_metrics
)
SELECT
    customer_id,
    region,
    acquisition_channel,
    tier,
    recency_days,
    frequency,
    monetary,
    r_score,
    f_score,
    m_score,
    CONCAT(r_score, f_score, m_score) AS rfm_code,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 3 AND f_score >= 3 THEN 'Loyal Customers'
        WHEN r_score >= 4 AND f_score <= 2 THEN 'Recent / Promising'
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At-Risk High Value'
        WHEN r_score <= 2 AND f_score <= 2 THEN 'Hibernating / Lost'
        ELSE 'Needs Attention'
    END AS segment
FROM rfm_scores
ORDER BY monetary DESC;
