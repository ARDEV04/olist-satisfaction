-- One row per order, joining everything the analyses need. Materialised as a table because
-- nearly every other query reads it.
--
-- Modelling decisions (each one affects the results, so they are explicit):
--   * An order can have several reviews (a customer may re-review). We keep the LATEST one,
--     by answer timestamp: it is the customer's final word.
--   * An order can contain several items from several sellers. The "primary" item is the most
--     expensive one (ties: lowest item number); category and primary_seller come from it.
--   * Delay is measured against the delivery date promised at purchase time:
--         delay_days = delivered - estimated   (> 0 means late)
--   * `analyzable` marks the population for satisfaction analysis: delivered, with a recorded
--     delivery date and a review. Orders that were never delivered cannot have a delivery delay.

DROP TABLE IF EXISTS order_facts;

CREATE TABLE order_facts AS
WITH ranked_reviews AS (
    SELECT order_id, score,
           ROW_NUMBER() OVER (
               PARTITION BY order_id
               ORDER BY answered_ts DESC, created_ts DESC, review_id DESC
           ) AS rn
    FROM order_reviews
),
latest_review AS (
    SELECT order_id, score AS review_score FROM ranked_reviews WHERE rn = 1
),
item_totals AS (
    SELECT order_id,
           COUNT(*)                  AS n_items,
           COUNT(DISTINCT seller_id) AS n_sellers,
           SUM(price)                AS items_value,
           SUM(freight)              AS freight_value
    FROM order_items
    GROUP BY order_id
),
ranked_items AS (
    SELECT order_id, product_id, seller_id,
           ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY price DESC, item_no) AS rn
    FROM order_items
),
payment_totals AS (
    SELECT order_id, SUM(value) AS payment_value, MAX(installments) AS max_installments
    FROM order_payments
    GROUP BY order_id
)
SELECT
    o.order_id,
    c.customer_unique_id,
    c.state                                       AS customer_state,
    o.status                                      AS order_status,
    o.purchase_ts,
    o.delivered_ts,
    o.estimated_ts,
    strftime('%Y-%m', o.purchase_ts)              AS purchase_month,
    julianday(o.delivered_ts) - julianday(o.purchase_ts)  AS delivery_days,
    julianday(o.delivered_ts) - julianday(o.estimated_ts) AS delay_days,
    CASE WHEN o.delivered_ts IS NULL THEN NULL
         WHEN o.delivered_ts > o.estimated_ts THEN 1 ELSE 0 END AS is_late,
    r.review_score,
    t.n_items,
    t.n_sellers,
    t.items_value,
    t.freight_value,
    CASE WHEN t.items_value + t.freight_value > 0
         THEN t.freight_value / (t.items_value + t.freight_value) END AS freight_share,
    p.payment_value,
    p.max_installments,
    COALESCE(tr.category_en, pr.category_pt, 'unknown') AS category,
    ri.seller_id                                  AS primary_seller_id,
    CASE WHEN o.status = 'delivered'
          AND o.delivered_ts IS NOT NULL
          AND r.review_score IS NOT NULL THEN 1 ELSE 0 END AS analyzable
FROM orders o
JOIN customers c           ON c.customer_id = o.customer_id
LEFT JOIN latest_review r  ON r.order_id = o.order_id
LEFT JOIN item_totals t    ON t.order_id = o.order_id
LEFT JOIN payment_totals p ON p.order_id = o.order_id
LEFT JOIN ranked_items ri  ON ri.order_id = o.order_id AND ri.rn = 1
LEFT JOIN products pr      ON pr.product_id = ri.product_id
LEFT JOIN category_translation tr ON tr.category_pt = pr.category_pt;

CREATE UNIQUE INDEX idx_order_facts_order ON order_facts (order_id);
CREATE INDEX idx_order_facts_customer ON order_facts (customer_unique_id);
CREATE INDEX idx_order_facts_month ON order_facts (purchase_month);
CREATE INDEX idx_order_facts_seller ON order_facts (primary_seller_id);
