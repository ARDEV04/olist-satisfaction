-- Monthly trend of volume, delivery performance and satisfaction.
-- Months with fewer than :min_orders orders are dropped: the first and last months of the
-- dataset are partial and would distort every rate.
-- LAG gives month-over-month growth; the framed AVG gives a 3-month moving late rate.

WITH monthly AS (
    SELECT
        purchase_month,
        COUNT(*)                                                       AS orders,
        ROUND(SUM(COALESCE(items_value, 0)), 2)                        AS gmv,
        AVG(CASE WHEN analyzable = 1 THEN is_late * 1.0 END)           AS late_rate,
        AVG(CASE WHEN analyzable = 1 THEN review_score * 1.0 END)      AS avg_score,
        AVG(CASE WHEN analyzable = 1 THEN delivery_days END)           AS avg_delivery_days
    FROM order_facts
    GROUP BY purchase_month
    HAVING COUNT(*) >= :min_orders
)
SELECT
    purchase_month,
    orders,
    gmv,
    ROUND(orders * 1.0 / LAG(orders) OVER (ORDER BY purchase_month) - 1, 4)       AS orders_mom_growth,
    ROUND(late_rate, 4)                                                           AS late_rate,
    ROUND(AVG(late_rate) OVER (ORDER BY purchase_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 4) AS late_rate_3m_avg,
    ROUND(avg_score, 3)                                                           AS avg_score,
    ROUND(avg_delivery_days, 2)                                                   AS avg_delivery_days
FROM monthly
ORDER BY purchase_month;
