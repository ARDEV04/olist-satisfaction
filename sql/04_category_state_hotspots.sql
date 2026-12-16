-- Where (product category x customer state) do late deliveries and unhappy customers cluster?
-- Parameters: :min_orders  minimum orders per cell, to avoid ranking noise.
-- `lift` compares each cell with the platform-wide rate, so values above 1 are worse than average.

WITH platform AS (
    SELECT AVG(is_late * 1.0) AS late_rate, AVG(review_score * 1.0) AS avg_score
    FROM order_facts WHERE analyzable = 1
),
cells AS (
    SELECT
        category,
        customer_state,
        COUNT(*)                            AS orders,
        AVG(is_late * 1.0)                  AS late_rate,
        AVG(review_score * 1.0)             AS avg_score,
        AVG(delivery_days)                  AS avg_delivery_days
    FROM order_facts
    WHERE analyzable = 1
    GROUP BY category, customer_state
    HAVING COUNT(*) >= :min_orders
)
SELECT
    c.category,
    c.customer_state,
    c.orders,
    ROUND(c.late_rate, 4)                          AS late_rate,
    ROUND(c.avg_score, 3)                          AS avg_score,
    ROUND(c.avg_delivery_days, 1)                  AS avg_delivery_days,
    ROUND(c.late_rate / p.late_rate, 2)            AS late_rate_lift,
    ROUND(c.avg_score - p.avg_score, 3)            AS score_vs_platform,
    RANK() OVER (ORDER BY c.late_rate DESC)        AS late_rate_rank
FROM cells c CROSS JOIN platform p
ORDER BY late_rate_rank, c.orders DESC;
