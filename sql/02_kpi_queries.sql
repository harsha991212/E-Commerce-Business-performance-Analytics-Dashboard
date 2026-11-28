-- =====================================================================
-- 02_kpi_queries.sql  |  Core KPI dashboard queries
-- Each query is tagged with "-- name: <id>"; the Python runner executes
-- every tagged query and saves the result to outputs/sql_results/<id>.csv
--
-- KPI definitions
--   GMV               : value of all placed orders after item discounts
--   Net Revenue       : GMV of Delivered orders only (excl. cancelled/returned)
--   AOV               : GMV / number of orders
--   Cancellation Rate : cancelled orders / all orders
--   Return Rate       : returned orders / non-cancelled orders
--   Gross Profit      : Net Revenue - COGS of delivered orders
-- =====================================================================

-- name: kpi_overall
SELECT
    COUNT(*)                                                         AS total_orders,
    COUNT(DISTINCT customer_id)                                      AS unique_customers,
    ROUND(SUM(gmv), 2)                                               AS gmv,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv END), 2) AS net_revenue,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv - cogs END), 2) AS gross_profit,
    ROUND(SUM(gmv) / COUNT(*), 2)                                    AS aov,
    ROUND(100.0 * SUM(order_status = 'Cancelled') / COUNT(*), 2)     AS cancellation_rate_pct,
    ROUND(100.0 * SUM(order_status = 'Returned')
          / SUM(order_status <> 'Cancelled'), 2)                     AS return_rate_pct,
    ROUND(100.0 * SUM(discount_amount) / SUM(gross_value), 2)        AS avg_discount_pct,
    SUM(units)                                                       AS units_sold
FROM order_summary;

-- name: kpi_by_year
SELECT
    order_year,
    COUNT(*)                                                         AS total_orders,
    COUNT(DISTINCT customer_id)                                      AS unique_customers,
    ROUND(SUM(gmv), 2)                                               AS gmv,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv END), 2) AS net_revenue,
    ROUND(SUM(gmv) / COUNT(*), 2)                                    AS aov,
    ROUND(100.0 * SUM(order_status = 'Cancelled') / COUNT(*), 2)     AS cancellation_rate_pct,
    ROUND(100.0 * SUM(order_status = 'Returned')
          / SUM(order_status <> 'Cancelled'), 2)                     AS return_rate_pct,
    ROUND(100.0 * SUM(discount_amount) / SUM(gross_value), 2)        AS avg_discount_pct
FROM order_summary
GROUP BY order_year
ORDER BY order_year;

-- name: monthly_kpis
WITH m AS (
    SELECT
        order_month,
        COUNT(*)                                                     AS orders,
        COUNT(DISTINCT customer_id)                                  AS active_customers,
        SUM(gmv)                                                     AS gmv,
        SUM(CASE WHEN order_status = 'Delivered' THEN gmv END)       AS net_revenue,
        SUM(order_status = 'Cancelled')                              AS cancelled_orders,
        SUM(discount_amount)                                         AS discount_amount,
        SUM(gross_value)                                             AS gross_value
    FROM order_summary
    GROUP BY order_month
)
SELECT
    order_month,
    orders,
    active_customers,
    ROUND(gmv, 2)                                                    AS gmv,
    ROUND(net_revenue, 2)                                            AS net_revenue,
    ROUND(gmv / orders, 2)                                           AS aov,
    ROUND(100.0 * cancelled_orders / orders, 2)                      AS cancellation_rate_pct,
    ROUND(100.0 * discount_amount / gross_value, 2)                  AS avg_discount_pct,
    ROUND(100.0 * (gmv - LAG(gmv) OVER (ORDER BY order_month))
          / LAG(gmv) OVER (ORDER BY order_month), 2)                 AS gmv_mom_growth_pct,
    ROUND(100.0 * (gmv - LAG(gmv, 12) OVER (ORDER BY order_month))
          / LAG(gmv, 12) OVER (ORDER BY order_month), 2)             AS gmv_yoy_growth_pct
FROM m
ORDER BY order_month;

-- name: category_performance
WITH c AS (
    SELECT
        category,
        COUNT(DISTINCT order_id)                                     AS orders,
        SUM(quantity)                                                AS units,
        SUM(gmv)                                                     AS gmv,
        SUM(CASE WHEN order_status = 'Delivered' THEN gmv END)       AS net_revenue,
        SUM(CASE WHEN order_status = 'Delivered' THEN gmv - cogs END) AS gross_profit,
        SUM(discount_amount) / SUM(gross_value)                      AS avg_discount,
        SUM(CASE WHEN order_year = 2023 THEN gmv END)                AS gmv_2023,
        SUM(CASE WHEN order_year = 2024 THEN gmv END)                AS gmv_2024,
        1.0 * COUNT(DISTINCT CASE WHEN order_status = 'Returned' THEN order_id END)
            / COUNT(DISTINCT CASE WHEN order_status <> 'Cancelled' THEN order_id END) AS return_rate
    FROM order_lines
    GROUP BY category
)
SELECT
    category,
    orders,
    units,
    ROUND(gmv, 2)                                                    AS gmv,
    ROUND(100.0 * gmv / SUM(gmv) OVER (), 2)                         AS gmv_share_pct,
    ROUND(net_revenue, 2)                                            AS net_revenue,
    ROUND(gross_profit, 2)                                           AS gross_profit,
    ROUND(100.0 * gross_profit / net_revenue, 2)                     AS gross_margin_pct,
    ROUND(100.0 * avg_discount, 2)                                   AS avg_discount_pct,
    ROUND(100.0 * return_rate, 2)                                    AS return_rate_pct,
    ROUND(gmv_2023, 2)                                               AS gmv_2023,
    ROUND(gmv_2024, 2)                                               AS gmv_2024,
    ROUND(100.0 * (gmv_2024 - gmv_2023) / gmv_2023, 2)               AS yoy_growth_pct
FROM c
ORDER BY gmv DESC;

-- name: region_performance
SELECT
    region,
    COUNT(*)                                                         AS orders,
    COUNT(DISTINCT customer_id)                                      AS customers,
    ROUND(SUM(gmv), 2)                                               AS gmv,
    ROUND(100.0 * SUM(gmv) / SUM(SUM(gmv)) OVER (), 2)               AS gmv_share_pct,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv END), 2) AS net_revenue,
    ROUND(SUM(gmv) / COUNT(*), 2)                                    AS aov,
    ROUND(100.0 * SUM(order_status = 'Cancelled') / COUNT(*), 2)     AS cancellation_rate_pct,
    ROUND(100.0 * SUM(payment_method = 'Cash on Delivery') / COUNT(*), 2) AS cod_share_pct,
    ROUND(100.0 * (SUM(CASE WHEN order_year = 2024 THEN gmv END)
                 - SUM(CASE WHEN order_year = 2023 THEN gmv END))
          / SUM(CASE WHEN order_year = 2023 THEN gmv END), 2)        AS yoy_growth_pct
FROM order_summary
GROUP BY region
ORDER BY gmv DESC;

-- name: payment_method_performance
SELECT
    payment_method,
    COUNT(*)                                                         AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)               AS order_share_pct,
    ROUND(SUM(gmv), 2)                                               AS gmv,
    ROUND(SUM(gmv) / COUNT(*), 2)                                    AS aov,
    ROUND(100.0 * SUM(order_status = 'Cancelled') / COUNT(*), 2)     AS cancellation_rate_pct
FROM order_summary
GROUP BY payment_method
ORDER BY orders DESC;

-- name: top_products
SELECT
    product_id,
    product_name,
    category,
    SUM(quantity)                                                    AS units,
    ROUND(SUM(gmv), 2)                                               AS gmv,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv END), 2) AS net_revenue,
    ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gmv - cogs END), 2) AS gross_profit
FROM order_lines
GROUP BY product_id
ORDER BY gmv DESC
LIMIT 15;

-- name: weekday_pattern
SELECT
    CASE CAST(STRFTIME('%w', order_date) AS INTEGER)
        WHEN 0 THEN '7-Sun' WHEN 1 THEN '1-Mon' WHEN 2 THEN '2-Tue' WHEN 3 THEN '3-Wed'
        WHEN 4 THEN '4-Thu' WHEN 5 THEN '5-Fri' ELSE '6-Sat' END     AS weekday,
    COUNT(*)                                                         AS orders,
    ROUND(SUM(gmv), 2)                                               AS gmv,
    ROUND(SUM(gmv) / COUNT(*), 2)                                    AS aov
FROM order_summary
GROUP BY weekday
ORDER BY weekday;
