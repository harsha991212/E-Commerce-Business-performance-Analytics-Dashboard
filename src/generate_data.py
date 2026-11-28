"""
Synthetic e-commerce dataset generator.

Produces a realistic, reproducible star-schema dataset (Jan 2023 - Dec 2024):
    customers.csv, products.csv, orders.csv, order_items.csv

The data intentionally contains real-world patterns so the analysis has
something to find:
    * Growth trend (~25-30% YoY) with festive-season peaks (Oct-Nov) and weekend uplift
    * Category mix shift (Electronics growing, Books declining)
    * A deep-discount Fashion campaign in H2-2024 (more orders, lower AOV)
    * A cancellation spike in the South region in Q3-2024 caused by a newly
      onboarded courier partner (Courier_C) combined with Cash-on-Delivery
    * Long-tail (Pareto) product popularity and heavy-tail customer loyalty
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
START_DATE = "2023-01-01"
END_DATE = "2024-12-31"
N_CUSTOMERS = 14_000

REGIONS = {"North": 0.24, "South": 0.26, "West": 0.22, "East": 0.16, "Central": 0.12}
CITIES = {
    "North": ["Delhi", "Chandigarh", "Jaipur", "Lucknow"],
    "South": ["Bengaluru", "Chennai", "Hyderabad", "Kochi"],
    "West": ["Mumbai", "Pune", "Ahmedabad", "Surat"],
    "East": ["Kolkata", "Bhubaneswar", "Patna", "Guwahati"],
    "Central": ["Indore", "Bhopal", "Nagpur", "Raipur"],
}
CHANNELS = {"Organic": 0.30, "Paid Search": 0.25, "Social Media": 0.20, "Referral": 0.12, "Email": 0.13}
AGE_GROUPS = {"18-24": 0.22, "25-34": 0.38, "35-44": 0.22, "45-54": 0.12, "55+": 0.06}

# category: (n_products, min_price, max_price, gross_margin, sub_categories)
CATEGORIES = {
    "Electronics": (70, 499, 34_999, 0.20, ["Smartphones", "Headphones", "Laptops", "Smartwatches", "Accessories"]),
    "Fashion": (110, 299, 3_999, 0.45, ["Men's Wear", "Women's Wear", "Footwear", "Bags", "Kids Wear"]),
    "Home & Kitchen": (70, 199, 9_999, 0.30, ["Cookware", "Appliances", "Decor", "Furnishing", "Storage"]),
    "Beauty": (50, 149, 2_499, 0.50, ["Skincare", "Makeup", "Haircare", "Fragrance"]),
    "Sports": (40, 299, 7_999, 0.28, ["Fitness", "Outdoor", "Cycling", "Team Sports"]),
    "Books": (40, 99, 999, 0.20, ["Fiction", "Non-Fiction", "Academic", "Children"]),
    "Toys": (30, 199, 3_999, 0.35, ["Educational", "Action Figures", "Board Games"]),
    "Grocery": (40, 49, 999, 0.15, ["Staples", "Snacks", "Beverages", "Organic"]),
}
CAT_NAMES = list(CATEGORIES)
BASE_CAT_MIX = np.array([0.14, 0.26, 0.15, 0.13, 0.08, 0.09, 0.06, 0.09])

MONTH_SEASONALITY = {1: 0.85, 2: 0.82, 3: 0.90, 4: 0.92, 5: 0.95, 6: 0.93,
                     7: 1.00, 8: 1.02, 9: 1.05, 10: 1.35, 11: 1.40, 12: 1.15}
COD_SHARE = {"North": 0.25, "South": 0.30, "West": 0.20, "East": 0.40, "Central": 0.38}
NON_COD_METHODS = {"UPI": 0.45, "Credit/Debit Card": 0.30, "Wallet": 0.12, "Net Banking": 0.13}


def _choice(rng, options: dict, size: int):
    keys = list(options)
    p = np.array(list(options.values()), dtype=float)
    return rng.choice(keys, size=size, p=p / p.sum())


def make_products(rng) -> pd.DataFrame:
    rows = []
    pid = 1
    for cat, (n, lo, hi, margin, subs) in CATEGORIES.items():
        prices = np.exp(rng.uniform(np.log(lo), np.log(hi), n))
        prices = np.maximum(np.round(prices / 100) * 100 - 1, lo)  # psychological pricing: x99
        for i in range(n):
            sub = subs[i % len(subs)]
            m = np.clip(margin + rng.normal(0, 0.04), 0.05, 0.7)
            rows.append({
                "product_id": f"P{pid:04d}",
                "product_name": f"{sub} {cat[:3].upper()}-{i + 1:03d}",
                "category": cat,
                "sub_category": sub,
                "list_price": float(prices[i]),
                "unit_cost": round(float(prices[i]) * (1 - m), 2),
            })
            pid += 1
    return pd.DataFrame(rows)


def make_daily_order_counts(rng, dates: pd.DatetimeIndex) -> np.ndarray:
    t = np.linspace(0, 1, len(dates))
    trend = 1 + 0.30 * t
    season = dates.month.map(MONTH_SEASONALITY).to_numpy()
    weekend = np.where(dates.day_of_week >= 5, 1.12, 1.0)
    # Fashion sale in H2-2024 pulls in extra orders
    sale = np.where((dates >= "2024-07-01"), 1.06, 1.0)
    lam = 60 * trend * season * weekend * sale
    return rng.poisson(lam)


def generate(out_dir: Path, seed: int = SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---------------- Products ----------------
    products = make_products(rng)
    cat_products = {c: products.loc[products.category == c, "product_id"].to_numpy() for c in CAT_NAMES}
    # Zipf-like popularity inside each category -> Pareto revenue concentration
    cat_weights = {}
    for c, ids in cat_products.items():
        w = 1 / np.arange(1, len(ids) + 1) ** 1.05
        rng.shuffle(w)
        # cheaper products sell more often (price elasticity)
        prices = products.set_index("product_id").loc[ids, "list_price"].to_numpy()
        w = w * (prices / np.median(prices)) ** -0.6
        cat_weights[c] = w / w.sum()
    price_map = products.set_index("product_id")["list_price"]

    # ---------------- Customers ----------------
    cust_ids = np.array([f"C{i:05d}" for i in range(1, N_CUSTOMERS + 1)])
    regions = _choice(rng, REGIONS, N_CUSTOMERS)
    cities = np.array([rng.choice(CITIES[r]) for r in regions])
    customers = pd.DataFrame({
        "customer_id": cust_ids,
        "region": regions,
        "city": cities,
        "acquisition_channel": _choice(rng, CHANNELS, N_CUSTOMERS),
        "age_group": _choice(rng, AGE_GROUPS, N_CUSTOMERS),
    })
    loyalty = rng.lognormal(0, 1.0, N_CUSTOMERS)
    loyalty /= loyalty.sum()

    # ---------------- Orders ----------------
    dates = pd.date_range(START_DATE, END_DATE, freq="D")
    counts = make_daily_order_counts(rng, dates)
    order_dates = np.repeat(dates.to_numpy(), counts)
    n_orders = len(order_dates)
    # add a random time-of-day
    order_ts = pd.to_datetime(order_dates) + pd.to_timedelta(rng.integers(0, 86_400, n_orders), unit="s")
    order_ts = order_ts.sort_values()

    order_cust_idx = rng.choice(N_CUSTOMERS, size=n_orders, p=loyalty)
    order_region = regions[order_cust_idx]

    cod_p = np.vectorize(COD_SHARE.get)(order_region)
    is_cod = rng.random(n_orders) < cod_p
    payment = np.where(is_cod, "Cash on Delivery", _choice(rng, NON_COD_METHODS, n_orders))

    q3_2024 = (order_ts >= "2024-07-01") & (order_ts < "2024-10-01")
    q3_2024 = np.asarray(q3_2024)
    south = order_region == "South"
    courier = rng.choice(["Courier_A", "Courier_B"], size=n_orders, p=[0.55, 0.45])
    # Courier_C onboarded for South in Jul-2024; heavy share in Q3, reduced in Q4 after issues
    c_share = np.where(south & q3_2024, 0.60,
                       np.where(south & (np.asarray(order_ts) >= np.datetime64("2024-10-01")), 0.15, 0.0))
    courier = np.where(rng.random(n_orders) < c_share, "Courier_C", courier)

    # ---------------- Order items ----------------
    n_items = rng.choice([1, 2, 3, 4], size=n_orders, p=[0.55, 0.28, 0.12, 0.05])
    item_order_idx = np.repeat(np.arange(n_orders), n_items)
    n_total_items = len(item_order_idx)
    item_ts = np.asarray(order_ts)[item_order_idx]
    t = (item_ts - np.datetime64(START_DATE)) / (np.datetime64(END_DATE) - np.datetime64(START_DATE))
    t = t.astype(float)
    h2_2024_item = item_ts >= np.datetime64("2024-07-01")

    # time-varying category mix
    mix = np.tile(BASE_CAT_MIX, (n_total_items, 1))
    mix[:, 0] += 0.06 * t                     # Electronics growing
    mix[:, 5] -= 0.05 * t                     # Books declining
    mix[:, 1] += np.where(h2_2024_item, 0.07, 0.0)  # Fashion sale boost
    mix = np.clip(mix, 0.01, None)
    mix /= mix.sum(axis=1, keepdims=True)
    u = rng.random(n_total_items)[:, None]
    cat_idx = (u > np.cumsum(mix, axis=1)).sum(axis=1)
    item_cat = np.array(CAT_NAMES)[cat_idx]

    item_product = np.empty(n_total_items, dtype=object)
    for c in CAT_NAMES:
        mask = item_cat == c
        item_product[mask] = rng.choice(cat_products[c], size=mask.sum(), p=cat_weights[c])

    qty = rng.choice([1, 2, 3], size=n_total_items, p=[0.82, 0.13, 0.05])
    qty = np.where(item_cat == "Grocery", rng.choice([1, 2, 3, 4], size=n_total_items, p=[0.4, 0.3, 0.2, 0.1]), qty)
    unit_price = price_map.loc[item_product].to_numpy()

    month = pd.DatetimeIndex(item_ts).month.to_numpy()
    disc = rng.choice([0.0, 0.05, 0.10, 0.15], size=n_total_items, p=[0.40, 0.30, 0.20, 0.10])
    disc = np.where(np.isin(month, [10, 11]), disc + 0.10, disc)  # festive sale
    fashion_sale = (item_cat == "Fashion") & h2_2024_item
    disc = np.where(fashion_sale, rng.choice([0.25, 0.30, 0.40, 0.50], size=n_total_items), disc)
    disc = np.round(disc, 2)

    order_items = pd.DataFrame({
        "order_item_id": np.arange(1, n_total_items + 1),
        "order_id": [f"O{i + 1:06d}" for i in item_order_idx],
        "product_id": item_product,
        "quantity": qty,
        "unit_price": unit_price,
        "discount_pct": disc,
    })

    # ---------------- Order status (root-cause signals) ----------------
    p_cancel = 0.05 + 0.04 * is_cod
    p_cancel += np.where(courier == "Courier_C", 0.08, 0.0)
    p_cancel += np.where((courier == "Courier_C") & is_cod, 0.14, 0.0)
    cancelled = rng.random(n_orders) < p_cancel

    has_fashion = np.zeros(n_orders, dtype=bool)
    has_fashion[np.unique(item_order_idx[item_cat == "Fashion"])] = True
    p_return = 0.03 + 0.06 * has_fashion
    returned = (~cancelled) & (rng.random(n_orders) < p_return)
    status = np.where(cancelled, "Cancelled", np.where(returned, "Returned", "Delivered"))

    base_days = rng.integers(2, 7, n_orders)
    delivery_days = np.where(courier == "Courier_C", base_days + rng.integers(3, 7, n_orders), base_days).astype(float)
    delivery_days[cancelled] = np.nan

    line_value = qty * unit_price * (1 - disc)
    order_value = np.bincount(item_order_idx, weights=line_value, minlength=n_orders)
    shipping_fee = np.where(order_value >= 499, 0, 49)

    orders = pd.DataFrame({
        "order_id": [f"O{i + 1:06d}" for i in range(n_orders)],
        "customer_id": cust_ids[order_cust_idx],
        "order_date": pd.DatetimeIndex(order_ts).strftime("%Y-%m-%d %H:%M:%S"),
        "order_status": status,
        "payment_method": payment,
        "courier_partner": courier,
        "delivery_days": delivery_days,
        "shipping_fee": shipping_fee,
    })

    # signup date = some days before first order; drop customers who never ordered
    first_order = orders.groupby("customer_id")["order_date"].min()
    customers = customers[customers.customer_id.isin(first_order.index)].copy()
    lag = pd.to_timedelta(rng.integers(0, 90, len(customers)), unit="D")
    customers["signup_date"] = (pd.to_datetime(customers.customer_id.map(first_order)).dt.normalize() - lag).dt.strftime("%Y-%m-%d")
    customers = customers[["customer_id", "signup_date", "region", "city", "acquisition_channel", "age_group"]]

    data = {"customers": customers, "products": products, "orders": orders, "order_items": order_items}
    for name, df in data.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
    return data


def main():
    ap = argparse.ArgumentParser(description="Generate the synthetic e-commerce dataset")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data" / "raw"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    data = generate(Path(args.out), args.seed)
    for k, v in data.items():
        print(f"{k:<12} {len(v):>8,} rows")


if __name__ == "__main__":
    main()
