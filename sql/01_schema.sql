-- =====================================================================
-- 01_schema.sql  |  Star schema + analytical views (SQLite dialect)
-- =====================================================================

DROP VIEW  IF EXISTS order_summary;
DROP VIEW  IF EXISTS order_lines;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id          TEXT PRIMARY KEY,
    signup_date          DATE NOT NULL,
    region               TEXT NOT NULL,
    city                 TEXT NOT NULL,
    acquisition_channel  TEXT NOT NULL,
    age_group            TEXT NOT NULL
);

CREATE TABLE products (
    product_id    TEXT PRIMARY KEY,
    product_name  TEXT NOT NULL,
    category      TEXT NOT NULL,
    sub_category  TEXT NOT NULL,
    list_price    REAL NOT NULL,
    unit_cost     REAL NOT NULL
);

CREATE TABLE orders (
    order_id         TEXT PRIMARY KEY,
    customer_id      TEXT NOT NULL REFERENCES customers(customer_id),
    order_date       TIMESTAMP NOT NULL,
    order_status     TEXT NOT NULL CHECK (order_status IN ('Delivered','Cancelled','Returned')),
    payment_method   TEXT NOT NULL,
    courier_partner  TEXT NOT NULL,
    delivery_days    REAL,
    shipping_fee     REAL NOT NULL
);

CREATE TABLE order_items (
    order_item_id  INTEGER PRIMARY KEY,
    order_id       TEXT NOT NULL REFERENCES orders(order_id),
    product_id     TEXT NOT NULL REFERENCES products(product_id),
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    unit_price     REAL NOT NULL,
    discount_pct   REAL NOT NULL CHECK (discount_pct BETWEEN 0 AND 1)
);

CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_date     ON orders(order_date);
CREATE INDEX idx_items_order     ON order_items(order_id);
CREATE INDEX idx_items_product   ON order_items(product_id);

-- ---------------------------------------------------------------------
-- Line-level fact view (one row per order item, all dimensions joined)
-- GMV  = quantity * unit_price * (1 - discount)  for every placed order
-- ---------------------------------------------------------------------
CREATE VIEW order_lines AS
SELECT
    oi.order_item_id,
    o.order_id,
    o.customer_id,
    DATE(o.order_date)                                   AS order_date,
    STRFTIME('%Y-%m', o.order_date)                      AS order_month,
    CAST(STRFTIME('%Y', o.order_date) AS INTEGER)        AS order_year,
    STRFTIME('%Y', o.order_date) || '-Q' ||
        ((CAST(STRFTIME('%m', o.order_date) AS INTEGER) + 2) / 3) AS order_quarter,
    o.order_status,
    o.payment_method,
    o.courier_partner,
    c.region,
    c.city,
    c.acquisition_channel,
    p.product_id,
    p.product_name,
    p.category,
    p.sub_category,
    oi.quantity,
    oi.unit_price,
    oi.discount_pct,
    oi.quantity * oi.unit_price                          AS gross_value,
    oi.quantity * oi.unit_price * oi.discount_pct        AS discount_amount,
    oi.quantity * oi.unit_price * (1 - oi.discount_pct)  AS gmv,
    oi.quantity * p.unit_cost                            AS cogs
FROM order_items oi
JOIN orders    o ON o.order_id    = oi.order_id
JOIN customers c ON c.customer_id = o.customer_id
JOIN products  p ON p.product_id  = oi.product_id;

-- ---------------------------------------------------------------------
-- Order-level view (one row per order)
-- ---------------------------------------------------------------------
CREATE VIEW order_summary AS
SELECT
    order_id,
    customer_id,
    order_date,
    order_month,
    order_year,
    order_quarter,
    order_status,
    payment_method,
    courier_partner,
    region,
    acquisition_channel,
    COUNT(*)             AS line_items,
    SUM(quantity)        AS units,
    SUM(gross_value)     AS gross_value,
    SUM(discount_amount) AS discount_amount,
    SUM(gmv)             AS gmv,
    SUM(cogs)            AS cogs
FROM order_lines
GROUP BY order_id;
