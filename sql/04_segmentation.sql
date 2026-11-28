-- =====================================================================
-- 04_segmentation.sql  |  Customer & product segmentation
-- =====================================================================

-- name: customer_rfm
-- Recency / Frequency / Monetary scoring (1-5) with NTILE, based on
-- non-cancelled orders. Snapshot date = day after the last order.
WITH snapshot AS (
    SELECT DATE(MAX(order_date), '+1 day') AS snap FROM order_summary
),
base AS (
    SELECT
        customer_id,
        CAST(JULIANDAY((SELECT snap FROM snapshot)) - JULIANDAY(MAX(order_date)) AS INTEGER) AS recency_days,
        COUNT(*)                                       AS frequency,
        ROUND(SUM(gmv), 2)                             AS monetary
    FROM order_summary
    WHERE order_status <> 'Cancelled'
    GROUP BY customer_id
),
scored AS (
    SELECT
        *,
        6 - NTILE(5) OVER (ORDER BY recency_days)      AS r_score,
        NTILE(5) OVER (ORDER BY frequency)             AS f_score,
        NTILE(5) OVER (ORDER BY monetary)              AS m_score
    FROM base
)
SELECT
    s.*,
    c.region,
    c.acquisition_channel,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 3 AND f_score >= 3                  THEN 'Loyal Customers'
        WHEN r_score >= 4 AND f_score <= 2                  THEN 'New / Promising'
        WHEN r_score  = 3 AND f_score <= 2                  THEN 'Need Attention'
        WHEN r_score <= 2 AND f_score >= 3                  THEN 'At Risk'
        ELSE                                                     'Hibernating'
    END AS rfm_segment
FROM scored s
JOIN customers c USING (customer_id);

-- name: product_abc
-- ABC classification on GMV: A = top 80% of revenue, B = next 15%, C = last 5%
WITH p AS (
    SELECT
        product_id, product_name, category,
        SUM(quantity)                                   AS units,
        SUM(gmv)                                        AS gmv,
        SUM(CASE WHEN order_year = 2023 THEN gmv END)   AS gmv_2023,
        SUM(CASE WHEN order_year = 2024 THEN gmv END)   AS gmv_2024,
        SUM(CASE WHEN order_status = 'Delivered' THEN gmv - cogs END)
            / SUM(CASE WHEN order_status = 'Delivered' THEN gmv END) AS gross_margin
    FROM order_lines
    GROUP BY product_id
),
ranked AS (
    SELECT
        *,
        SUM(gmv) OVER (ORDER BY gmv DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            / SUM(gmv) OVER ()                          AS cum_share,
        ROW_NUMBER() OVER (ORDER BY gmv DESC)           AS gmv_rank
    FROM p
)
SELECT
    product_id, product_name, category, units,
    ROUND(gmv, 2)                                       AS gmv,
    ROUND(100.0 * (COALESCE(gmv_2024, 0) - gmv_2023) / gmv_2023, 2) AS yoy_growth_pct,
    ROUND(100.0 * gross_margin, 2)                      AS gross_margin_pct,
    gmv_rank,
    ROUND(100.0 * cum_share, 2)                         AS cum_gmv_share_pct,
    CASE WHEN cum_share <= 0.80 THEN 'A'
         WHEN cum_share <= 0.95 THEN 'B'
         ELSE 'C' END                                   AS abc_class
FROM ranked
ORDER BY gmv_rank;

-- name: cohort_retention
-- Monthly acquisition cohorts (first order month) and % active N months later
WITH first_order AS (
    SELECT customer_id, MIN(order_month) AS cohort_month
    FROM order_summary
    GROUP BY customer_id
),
activity AS (
    SELECT DISTINCT
        f.cohort_month,
        o.customer_id,
        (CAST(SUBSTR(o.order_month, 1, 4) AS INTEGER) - CAST(SUBSTR(f.cohort_month, 1, 4) AS INTEGER)) * 12
      + (CAST(SUBSTR(o.order_month, 6, 2) AS INTEGER) - CAST(SUBSTR(f.cohort_month, 6, 2) AS INTEGER)) AS month_number
    FROM order_summary o
    JOIN first_order f USING (customer_id)
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS customers FROM first_order GROUP BY cohort_month
)
SELECT
    a.cohort_month,
    s.customers                                          AS cohort_size,
    a.month_number,
    COUNT(*)                                             AS active_customers,
    ROUND(100.0 * COUNT(*) / s.customers, 2)             AS retention_pct
FROM activity a
JOIN cohort_size s USING (cohort_month)
WHERE a.month_number <= 12
GROUP BY a.cohort_month, a.month_number
ORDER BY a.cohort_month, a.month_number;

-- name: repeat_purchase
SELECT
    CASE WHEN n = 1 THEN '1 order' WHEN n = 2 THEN '2 orders'
         WHEN n BETWEEN 3 AND 5 THEN '3-5 orders' ELSE '6+ orders' END AS order_bucket,
    COUNT(*)                                             AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)   AS customer_share_pct,
    ROUND(SUM(total_gmv), 2)                             AS gmv,
    ROUND(100.0 * SUM(total_gmv) / SUM(SUM(total_gmv)) OVER (), 2) AS gmv_share_pct
FROM (
    SELECT customer_id, COUNT(*) AS n, SUM(gmv) AS total_gmv
    FROM order_summary GROUP BY customer_id
)
GROUP BY order_bucket
ORDER BY MIN(n);
