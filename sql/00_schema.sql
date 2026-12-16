-- Typed schema for the Olist marketplace dataset. Timestamps are stored as ISO-8601 text
-- ("YYYY-MM-DD HH:MM:SS") so SQLite's date functions (julianday, strftime) work on them.

CREATE TABLE customers (
    customer_id        TEXT PRIMARY KEY,   -- one per ORDER, not per person
    customer_unique_id TEXT NOT NULL,      -- identifies the person across orders
    zip_prefix         TEXT,
    city               TEXT,
    state              TEXT
);

CREATE TABLE sellers (
    seller_id  TEXT PRIMARY KEY,
    zip_prefix TEXT,
    city       TEXT,
    state      TEXT
);

CREATE TABLE category_translation (
    category_pt TEXT PRIMARY KEY,
    category_en TEXT NOT NULL
);

CREATE TABLE products (
    product_id  TEXT PRIMARY KEY,
    category_pt TEXT,
    name_len    INTEGER,
    desc_len    INTEGER,
    photos_qty  INTEGER,
    weight_g    REAL,
    length_cm   REAL,
    height_cm   REAL,
    width_cm    REAL
);

CREATE TABLE orders (
    order_id     TEXT PRIMARY KEY,
    customer_id  TEXT NOT NULL REFERENCES customers (customer_id),
    status       TEXT NOT NULL,
    purchase_ts  TEXT NOT NULL,
    approved_ts  TEXT,
    carrier_ts   TEXT,
    delivered_ts TEXT,
    estimated_ts TEXT
);

CREATE TABLE order_items (
    order_id    TEXT NOT NULL REFERENCES orders (order_id),
    item_no     INTEGER NOT NULL,
    product_id  TEXT REFERENCES products (product_id),
    seller_id   TEXT REFERENCES sellers (seller_id),
    shipping_limit_ts TEXT,
    price       REAL NOT NULL CHECK (price >= 0),
    freight     REAL NOT NULL CHECK (freight >= 0),
    PRIMARY KEY (order_id, item_no)
);

CREATE TABLE order_payments (
    order_id     TEXT NOT NULL REFERENCES orders (order_id),
    sequential   INTEGER NOT NULL,
    type         TEXT,
    installments INTEGER,
    value        REAL NOT NULL CHECK (value >= 0),
    PRIMARY KEY (order_id, sequential)
);

-- review_id is NOT unique in the source data, so there is no primary key here.
CREATE TABLE order_reviews (
    review_id       TEXT NOT NULL,
    order_id        TEXT NOT NULL REFERENCES orders (order_id),
    score           INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    comment_title   TEXT,
    comment_message TEXT,
    created_ts      TEXT,
    answered_ts     TEXT
);

CREATE INDEX idx_customers_unique ON customers (customer_unique_id);
CREATE INDEX idx_orders_customer  ON orders (customer_id);
CREATE INDEX idx_orders_purchase  ON orders (purchase_ts);
CREATE INDEX idx_items_seller     ON order_items (seller_id);
CREATE INDEX idx_items_product    ON order_items (product_id);
CREATE INDEX idx_reviews_order    ON order_reviews (order_id);
