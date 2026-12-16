-- Seller performance scorecard. Grain: (order, seller) pairs, so an order with two sellers is
-- counted once for each. Reviews are per ORDER and cannot be split between sellers; that is a
-- known limitation, and it affects only ~1% of orders (multi-seller orders).
--
-- Parameters: :min_orders  sellers below this volume are shown but not ranked (too noisy).
--
-- The final SELECT adds a Pareto column: the cumulative share of all low reviews contributed by
-- sellers when sorted worst-first, which answers "how concentrated is the problem?".

WITH order_seller AS (
    SELECT DISTINCT order_id, seller_id FROM order_items
),
seller_gmv AS (
    SELECT seller_id, SUM(price) AS gmv FROM order_items GROUP BY seller_id
),
per_seller AS (
    SELECT
        os.seller_id,
        COUNT(*)                                              AS orders,
        SUM(f.is_late)                                        AS late_orders,
        AVG(f.is_late * 1.0)                                  AS late_rate,
        AVG(f.review_score * 1.0)                             AS avg_score,
        SUM(CASE WHEN f.review_score <= 2 THEN 1 ELSE 0 END)  AS low_reviews
    FROM order_seller os
    JOIN order_facts f ON f.order_id = os.order_id
    WHERE f.analyzable = 1
    GROUP BY os.seller_id
),
enriched AS (
    SELECT
        p.*,
        p.low_reviews * 1.0 / p.orders                        AS low_review_rate,
        s.state, s.city,
        COALESCE(g.gmv, 0)                                    AS gmv,
        CASE WHEN p.orders >= :min_orders THEN 1 ELSE 0 END   AS eligible
    FROM per_seller p
    JOIN sellers s ON s.seller_id = p.seller_id
    LEFT JOIN seller_gmv g ON g.seller_id = p.seller_id
),
ranked AS (
    SELECT
        e.*,
        NTILE(10) OVER (PARTITION BY eligible ORDER BY late_rate DESC, seller_id)   AS late_rate_decile_worst_first,
        RANK()    OVER (PARTITION BY eligible ORDER BY low_review_rate DESC, orders DESC) AS low_review_rank,
        SUM(low_reviews) OVER ()                                                    AS platform_low_reviews
    FROM enriched e
)
SELECT
    seller_id, state, city, orders, late_orders,
    ROUND(late_rate, 4)       AS late_rate,
    ROUND(avg_score, 3)       AS avg_score,
    low_reviews,
    ROUND(low_review_rate, 4) AS low_review_rate,
    ROUND(gmv, 2)             AS gmv,
    eligible,
    late_rate_decile_worst_first,
    low_review_rank,
    ROUND(
        SUM(low_reviews) OVER (ORDER BY low_reviews DESC, seller_id ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        * 1.0 / platform_low_reviews, 4
    )                         AS cumulative_share_of_low_reviews
FROM ranked
ORDER BY low_reviews DESC, seller_id;
