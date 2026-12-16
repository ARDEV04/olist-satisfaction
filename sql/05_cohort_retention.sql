-- Monthly acquisition cohorts and how many customers come back.
-- A "customer" is customer_unique_id (customer_id is minted per order and would show 0% repeat).
-- Cancelled and unavailable orders are excluded: they are not real purchases.
-- months_since = 0 is the acquisition month and is 100% by construction.

WITH purchases AS (
    SELECT DISTINCT customer_unique_id, purchase_month
    FROM order_facts
    WHERE order_status NOT IN ('canceled', 'unavailable')
),
first_purchase AS (
    SELECT customer_unique_id, MIN(purchase_month) AS cohort_month
    FROM purchases
    GROUP BY customer_unique_id
),
activity AS (
    SELECT
        f.cohort_month,
        (CAST(substr(p.purchase_month, 1, 4) AS INTEGER) * 12 + CAST(substr(p.purchase_month, 6, 2) AS INTEGER))
      - (CAST(substr(f.cohort_month, 1, 4) AS INTEGER) * 12 + CAST(substr(f.cohort_month, 6, 2) AS INTEGER)) AS months_since,
        COUNT(DISTINCT p.customer_unique_id) AS active_customers
    FROM purchases p
    JOIN first_purchase f ON f.customer_unique_id = p.customer_unique_id
    GROUP BY f.cohort_month, months_since
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS cohort_size FROM first_purchase GROUP BY cohort_month
)
SELECT
    a.cohort_month,
    a.months_since,
    s.cohort_size,
    a.active_customers,
    ROUND(a.active_customers * 1.0 / s.cohort_size, 5) AS retention
FROM activity a
JOIN cohort_size s USING (cohort_month)
WHERE s.cohort_size >= :min_cohort_size
ORDER BY a.cohort_month, a.months_since;
