-- =====================================================================
-- 03_root_cause_analysis.sql  |  Drill-downs behind metric changes
-- =====================================================================

-- ---------------------------------------------------------------------
-- Q1. Why did the cancellation rate jump in Q3-2024?
-- ---------------------------------------------------------------------

-- name: rca_cancellation_by_quarter_region
SELECT
    order_quarter,
    region,
    COUNT(*)                                                     AS orders,
    SUM(order_status = 'Cancelled')                              AS cancelled,
    ROUND(100.0 * SUM(order_status = 'Cancelled') / COUNT(*), 2) AS cancellation_rate_pct
FROM order_summary
GROUP BY order_quarter, region
ORDER BY order_quarter, region;

-- name: rca_cancellation_south_courier_payment
-- South region, Q2 vs Q3 2024, split by courier and COD / prepaid
SELECT
    order_quarter,
    courier_partner,
    CASE WHEN payment_method = 'Cash on Delivery' THEN 'COD' ELSE 'Prepaid' END AS payment_type,
    COUNT(*)                                                     AS orders,
    ROUND(100.0 * SUM(order_status = 'Cancelled') / COUNT(*), 2) AS cancellation_rate_pct
FROM order_summary
WHERE region = 'South'
  AND order_quarter IN ('2024-Q2', '2024-Q3', '2024-Q4')
GROUP BY order_quarter, courier_partner, payment_type
ORDER BY order_quarter, courier_partner, payment_type;

-- name: rca_delivery_days_by_courier
SELECT
    s.courier_partner,
    COUNT(*)                                                     AS orders,
    ROUND(AVG(o.delivery_days), 2)                               AS avg_delivery_days,
    ROUND(100.0 * SUM(s.order_status = 'Cancelled') / COUNT(*), 2) AS cancellation_rate_pct
FROM order_summary s
JOIN orders o USING (order_id)
GROUP BY s.courier_partner
ORDER BY s.courier_partner;

-- ---------------------------------------------------------------------
-- Q2. Why did AOV fall in H2-2024 while orders grew?
-- ---------------------------------------------------------------------

-- name: rca_aov_by_half
SELECT
    order_year || '-H' || CASE WHEN CAST(SUBSTR(order_month, 6, 2) AS INTEGER) <= 6 THEN 1 ELSE 2 END AS half,
    COUNT(*)                                                     AS orders,
    ROUND(SUM(gmv), 2)                                           AS gmv,
    ROUND(SUM(gmv) / COUNT(*), 2)                                AS aov,
    ROUND(AVG(units), 3)                                         AS units_per_order,
    ROUND(100.0 * SUM(discount_amount) / SUM(gross_value), 2)    AS avg_discount_pct
FROM order_summary
GROUP BY half
ORDER BY half;

-- name: rca_category_mix_discount_by_half
SELECT
    order_year || '-H' || CASE WHEN CAST(SUBSTR(order_month, 6, 2) AS INTEGER) <= 6 THEN 1 ELSE 2 END AS half,
    category,
    SUM(quantity)                                                AS units,
    ROUND(SUM(gmv), 2)                                           AS gmv,
    ROUND(100.0 * SUM(quantity) / SUM(SUM(quantity)) OVER (PARTITION BY
        order_year || '-H' || CASE WHEN CAST(SUBSTR(order_month, 6, 2) AS INTEGER) <= 6 THEN 1 ELSE 2 END), 2) AS unit_share_pct,
    ROUND(SUM(gmv) / SUM(quantity), 2)                           AS net_price_per_unit,
    ROUND(100.0 * SUM(discount_amount) / SUM(gross_value), 2)    AS avg_discount_pct
FROM order_lines
GROUP BY half, category
ORDER BY half, category;

-- name: rca_fashion_discount_impact
SELECT
    order_month,
    SUM(quantity)                                                AS fashion_units,
    ROUND(SUM(gmv), 2)                                           AS fashion_gmv,
    ROUND(100.0 * SUM(discount_amount) / SUM(gross_value), 2)    AS avg_discount_pct,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv - cogs END), 2) AS gross_profit,
    ROUND(100.0 * SUM(CASE WHEN order_status = 'Delivered' THEN gmv - cogs END)
          / SUM(CASE WHEN order_status = 'Delivered' THEN gmv END), 2) AS gross_margin_pct
FROM order_lines
WHERE category = 'Fashion'
GROUP BY order_month
ORDER BY order_month;
