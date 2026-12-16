-- How does review score change with delivery performance?
-- Buckets are defined against the PROMISED date (delay_days = delivered - estimated).
-- `share_of_orders` uses a window function over the whole result so it always sums to 1.

WITH bucketed AS (
    SELECT
        CASE
            WHEN delay_days <= -10 THEN '1. 10+ days early'
            WHEN delay_days <= -3  THEN '2. 3-10 days early'
            WHEN delay_days <=  0  THEN '3. on time (up to 3 days early)'
            WHEN delay_days <=  3  THEN '4. 0-3 days late'
            WHEN delay_days <=  7  THEN '5. 3-7 days late'
            WHEN delay_days <= 14  THEN '6. 7-14 days late'
            ELSE                        '7. 14+ days late'
        END AS delay_bucket,
        review_score
    FROM order_facts
    WHERE analyzable = 1
)
SELECT
    delay_bucket,
    COUNT(*)                                            AS orders,
    ROUND(AVG(review_score), 3)                         AS avg_score,
    ROUND(AVG(CASE WHEN review_score <= 2 THEN 1.0 ELSE 0.0 END), 4) AS low_review_rate,
    ROUND(AVG(CASE WHEN review_score = 5 THEN 1.0 ELSE 0.0 END), 4)  AS five_star_rate,
    ROUND(COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (), 4)    AS share_of_orders
FROM bucketed
GROUP BY delay_bucket
ORDER BY delay_bucket;
