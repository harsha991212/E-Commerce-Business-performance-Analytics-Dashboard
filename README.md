# E-Commerce Business Performance Analytics

End-to-end analytics project on **54,937 e-commerce orders (91,579 order lines, 11,516 customers, 450 products, Jan 2023 to Dec 2024)** using **SQL, Python and Excel**. It covers sales, customer, product and regional performance. It builds a KPI dashboard and uses root-cause analysis to explain why key metrics moved.

**Tech stack:** SQL (SQLite with window functions, CTEs and views), Python (pandas, NumPy, Matplotlib, openpyxl), Excel (native-chart KPI dashboard), business analytics (RFM, ABC/Pareto, cohort retention, variance decomposition).

> **About the data:** the dataset is synthetic. `src/generate_data.py` generates it with a fixed seed, so every number below can be reproduced. It is modelled on a mid-size Indian e-commerce marketplace and includes realistic patterns: seasonality, festive peaks, category mix shifts, a discount campaign, an operational incident, a long-tail product catalogue and heavy-tail customer loyalty. The analysis finds these patterns from the data alone.

---

## Project structure

```
ecommerce-business-analytics/
├── run_pipeline.py              # one command: data -> SQL -> analysis -> charts -> Excel
├── requirements.txt
├── data/
│   └── raw/                     # customers, products, orders, order_items (CSV)
├── sql/
│   ├── 01_schema.sql            # star schema, constraints, indexes, analytical views
│   ├── 02_kpi_queries.sql       # GMV, orders, AOV, cancellation, category/region/payment KPIs
│   ├── 03_root_cause_analysis.sql  # drill-downs behind metric changes
│   └── 04_segmentation.sql      # RFM, ABC classification, cohort retention, repeat purchase
├── src/
│   ├── generate_data.py         # reproducible synthetic dataset generator
│   ├── sql_runner.py            # loads SQLite, data-quality checks, runs tagged SQL queries
│   ├── analysis.py              # GMV/AOV bridges, cancellation attribution, segments, charts
│   └── excel_dashboard.py       # Excel KPI dashboard with native charts
└── outputs/
    ├── Ecommerce_KPI_Dashboard.xlsx   # 13-sheet Excel dashboard
    ├── charts/                        # 9 PNG charts
    ├── sql_results/                   # every SQL query result (CSV)
    └── analysis_results/              # Python root-cause & segmentation outputs (CSV)
```

## How to run

```bash
pip install -r requirements.txt
python run_pipeline.py                 # full run (about 30-60 s)
python run_pipeline.py --skip-generate # reuse the existing CSVs
```

The pipeline:
1. Generates the dataset, or reuses `data/raw/`.
2. Loads the data into SQLite (`data/ecommerce.db`) and runs data-quality checks: orphan keys, orders without items, invalid prices and duplicate IDs.
3. Runs every SQL query tagged `-- name: <id>` and saves the results to `outputs/sql_results/<id>.csv`.
4. Runs the Python root-cause decompositions and segmentation, then draws the charts.
5. Builds `outputs/Ecommerce_KPI_Dashboard.xlsx`.

## Data model

| Table | Grain | Key columns |
|---|---|---|
| `customers` | 1 row per customer | region, city, acquisition_channel, age_group, signup_date |
| `products` | 1 row per SKU | category, sub_category, list_price, unit_cost |
| `orders` | 1 row per order | order_date, order_status, payment_method, courier_partner, delivery_days |
| `order_items` | 1 row per order line | quantity, unit_price, discount_pct |

There are two views on top of the tables. `order_lines` holds line-level facts with all dimensions joined. `order_summary` holds order-level facts.

## KPI definitions

| KPI | Definition |
|---|---|
| GMV | Σ quantity × unit price × (1 − discount), over all placed orders |
| Net Revenue | GMV of **Delivered** orders only |
| Gross Profit | Net Revenue − COGS of delivered orders |
| AOV | GMV ÷ orders |
| Cancellation Rate | cancelled orders ÷ all orders |
| Return Rate | returned orders ÷ non-cancelled orders |
| Avg Discount % | discount amount ÷ pre-discount value |

---

## Headline KPIs

| Metric | 2023 | 2024 | Change |
|---|---:|---:|---:|
| GMV | ₹98.9M | ₹120.5M | **+21.8%** |
| Orders | 25,402 | 29,535 | +16.3% |
| AOV | ₹3,895 | ₹4,079 | +4.7% |
| Cancellation rate | 6.24% | 6.85% | +0.61 pp |
| Return rate | 5.16% | 5.32% | +0.16 pp |
| Avg discount | 7.4% | 10.5% | +3.0 pp |

Over the two years, GMV was **₹219.4M**, net revenue was **₹193.9M** and gross profit was **₹34.9M**.

![KPI trends](outputs/charts/01_monthly_kpi_trends.png)

---

## Key findings

### 1. Growth came mainly from more orders, and from Electronics
- The GMV bridge splits the +₹21.5M change into **+₹16.1M from order volume (75%)** and +₹5.4M from higher AOV (25%).
- **Electronics delivered 85% of the GMV growth**, at +34.5% year on year. It is 57% of GMV but has the thinnest margin (about 11%).
- **Books fell 25.8%** year on year. It is the only category that declined.
- Seasonality is strong. October and November (the festive season) run about 40% above the yearly average, and weekends carry about 12% more orders than weekdays.

![GMV bridge](outputs/charts/02_gmv_bridge_yoy.png)
![Category performance](outputs/charts/03_category_performance.png)

### 2. Root cause: cancellations jumped in Q3 2024 because of a new courier in the South
- The overall cancellation rate peaked at 9.3% in September 2024. The usual range is 5–7%.
- Drilling down by quarter and region isolates the change. The South's rate went from **5.1% in Q2 to 14.8% in Q3**, and the South accounts for **more than 100% of the excess cancellations**, because the other regions were flat or improved.
- Inside the South, the cause is **Courier_C**, which was onboarded in July 2024. Its average delivery time is **8.4 days, against 4.0 days** for the other couriers. Its cancellation rate is **35.9% on Cash-on-Delivery orders** and 13.4% on prepaid orders. Courier_A and Courier_B ran at 3.8–11.3% over the same period.
- When Courier_C's share of South orders was cut from about 60% to about 15% in Q4, the South's rate recovered to 8.4%.
- Across the whole business, COD orders cancel at **9.7%**, against about 5.3% for prepaid orders.

![Cancellation RCA](outputs/charts/05_cancellation_root_cause.png)

### 3. Root cause: AOV fell 8.4% in H2 2024 because of discount depth, not the basket
- AOV dropped from ₹4,295 in H1 2024 to ₹3,933 in H2 2024 (−₹362).
- The AOV bridge splits this into: units per order **+₹1**, category mix **+₹14**, list price **+₹27** and **discount depth −₹404**. Of the −₹404, **₹261 comes from Fashion**.
- The deep-discount Fashion campaign raised the Fashion discount from about 5% to **35.9%**. Comparing H2 2024 with H2 2023:
  - Fashion units: **+37%**
  - Fashion GMV: **−2.4%**
  - Fashion gross profit: **−70%** (from ₹3.2M to ₹1.0M)
- The campaign bought volume but did not grow revenue, and it cut profit.

![AOV bridge](outputs/charts/06_aov_bridge.png)

### 4. Customer segmentation (RFM)
| Segment | % of customers | % of GMV | Action |
|---|---:|---:|---|
| Champions | 20.4% | **53.4%** | Loyalty programme, early access |
| Loyal Customers | 25.8% | 24.0% | Cross-sell, upgrade to Champions |
| At Risk | 13.8% | 13.4% | **Win-back campaign** (₹27.4M historical GMV, about 270 days since last order) |
| Hibernating | 26.2% | 6.1% | Low-cost reactivation only |
| New / Promising | 7.4% | 1.6% | Second-order nudge |
| Need Attention | 6.4% | 1.5% | Personalised offers |

- Customers with 6 or more orders are **26% of the base and generate 62% of GMV**. 24% of customers ordered only once.
- Cohort retention is 10–20% a month and is weaker for the 2024 cohorts. This is an early warning on acquisition quality.

![RFM](outputs/charts/07_rfm_segments.png)
![Cohorts](outputs/charts/09_cohort_retention.png)

### 5. Product segmentation (ABC and growth matrix)
- **Pareto:** 73 of 450 products (**16% of SKUs**) generate **80% of GMV** (class A).
- In the growth matrix:
  - **Stars** (high GMV, growing, 118 SKUs) generate **72% of GMV**.
  - **Underperformers** (low GMV, declining, 136 SKUs) generate only 3%. They are candidates for delisting or bundling.

![Pareto](outputs/charts/08_product_pareto.png)

### 6. Regional performance
- The South is the largest region (26.5% of GMV), but it also has the highest cancellation rate (7.9%) because of the Courier_C incident.
- Central (+26.4%) and East (+24.4%) are growing fastest. They also have the highest COD share (about 39%). Moving these customers to prepaid payments is a lever for margin and for cancellations.

![Regions](outputs/charts/04_region_performance.png)

---

## Recommendations
1. **Logistics SLA:** gate new courier partners behind a pilot with delivery-time and cancellation thresholds. Restricting COD on slow routes could have prevented about 190 excess cancellations in Q3 2024.
2. **Discount governance:** cap Fashion discounts at a margin floor. The 30–50% discounts in H2 2024 added units but destroyed about 70% of Fashion gross profit.
3. **Prepaid incentives:** in the East and Central regions, where COD is about 39% of orders, use prepaid incentives to cut the roughly 4.4 pp cancellation gap between COD and prepaid orders.
4. **Retention:** run a win-back campaign for the At Risk segment (13.4% of GMV), and run a second-order programme, because 24% of customers ordered only once.
5. **Portfolio:** protect the class A Stars (keep them in stock and featured), and review the 136 Underperformer SKUs and the declining Books category.

## Excel dashboard
`outputs/Ecommerce_KPI_Dashboard.xlsx` contains:
- **Dashboard sheet:** KPI tiles (GMV, Net Revenue, Orders, AOV, Cancellation Rate, Return Rate, each with year-on-year change) and 10 native Excel charts (monthly GMV, orders, AOV and cancellation; category GMV and growth; regional GMV and cancellation; RFM GMV share; cancellation by payment method).
- **Data and analysis sheets:** Monthly_Trend, Category, Region, Payment, Top_Products, Customer_Segments, Product_Segments, Product_ABC, Repeat_Purchase, Root_Cause (all bridges and attributions), Cohort_Retention (as a heatmap) and KPI_Definitions.

## SQL techniques used
CTEs, window functions (`LAG` for month-on-month and year-on-year change, `NTILE` for RFM scores, running `SUM() OVER` for Pareto, `SUM() OVER (PARTITION BY ...)` for mix shares), conditional aggregation, cohort date arithmetic, analytical views, constraints and indexes.
