-- Customer segmentation on Recency, Frequency and Monetary value.
-- Olist is a marketplace where ~97% of customers buy once, so frequency barely varies. The
-- segmentation therefore leans on recency x monetary value, with repeat buyers split out.
--   R: NTILE(5) on days since last purchase (5 = most recent)
--   M: NTILE(5) on total spend (5 = highest)
--   F: 1 order -> 1, 2 orders -> 2, 3+ -> 3
-- The reference date is the last purchase in the data, so results are reproducible.

WITH base AS (
    SELECT
        customer_unique_id,
        COUNT(*)                                                       AS frequency,
        SUM(COALESCE(payment_value, COALESCE(items_value, 0) + COALESCE(freight_value, 0))) AS monetary,
        MAX(purchase_ts)                                               AS last_purchase
    FROM order_facts
    WHERE order_status NOT IN ('canceled', 'unavailable')
    GROUP BY customer_unique_id
),
reference AS (
    SELECT MAX(purchase_ts) AS ref_ts FROM order_facts
),
scored AS (
    SELECT
        b.*,
        julianday(r.ref_ts) - julianday(b.last_purchase) AS recency_days,
        NTILE(5) OVER (ORDER BY julianday(r.ref_ts) - julianday(b.last_purchase) DESC, b.customer_unique_id) AS r_score,
        NTILE(5) OVER (ORDER BY b.monetary, b.customer_unique_id)                                            AS m_score,
        CASE WHEN b.frequency >= 3 THEN 3 WHEN b.frequency = 2 THEN 2 ELSE 1 END                             AS f_score
    FROM base b CROSS JOIN reference r
),
segmented AS (
    SELECT *,
        CASE
            WHEN f_score >= 2                  THEN 'Repeat buyers'
            WHEN r_score >= 4 AND m_score >= 4 THEN 'Recent high-value'
            WHEN r_score >= 4                  THEN 'Recent, lower value'
            WHEN m_score >= 4                  THEN 'Lapsed high-value'
            ELSE                                    'Lapsed, lower value'
        END AS segment
    FROM scored
)
SELECT
    segment,
    COUNT(*)                                              AS customers,
    ROUND(COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (), 4)      AS share_of_customers,
    ROUND(SUM(monetary), 2)                               AS revenue,
    ROUND(SUM(monetary) * 1.0 / SUM(SUM(monetary)) OVER (), 4) AS share_of_revenue,
    ROUND(AVG(monetary), 2)                               AS avg_spend,
    ROUND(AVG(frequency), 3)                              AS avg_orders,
    ROUND(AVG(recency_days), 1)                           AS avg_recency_days
FROM segmented
GROUP BY segment
ORDER BY revenue DESC;
