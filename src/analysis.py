"""
Python analysis layer: trend & root-cause decomposition, segmentation summaries
and static charts. Consumes the SQL result tables produced by sql_runner.py.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mtick  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CHART_DIR = ROOT / "outputs" / "charts"

# Validated categorical palette (fixed order) + neutrals
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948")
GRAY, INK, INK_2 = "#b4b2aa", "#0b0b0b", "#52514e"
SEQ_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

plt.rcParams.update({
    "figure.dpi": 130, "savefig.dpi": 130, "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#c9c7bf", "axes.labelcolor": INK_2, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlecolor": INK, "axes.titlelocation": "left",
    "xtick.color": INK_2, "ytick.color": INK_2, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": "#ecebe6", "grid.linewidth": 0.8, "legend.frameon": False,
    "figure.facecolor": "#fcfcfb", "axes.axisbelow": True, "axes.facecolor": "#fcfcfb",
})


def inr_millions(x, _=None):
    return f"₹{x / 1e6:,.0f}M"


def _save(fig, name: str) -> Path:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    path = CHART_DIR / name
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


# ----------------------------------------------------------------------------
# Root-cause decompositions
# ----------------------------------------------------------------------------
def gmv_bridge(kpi_by_year: pd.DataFrame) -> pd.DataFrame:
    """GMV change 2023 -> 2024 split into volume (orders) and AOV effects."""
    a, b = kpi_by_year.iloc[0], kpi_by_year.iloc[1]
    volume = (b.total_orders - a.total_orders) * a.aov
    aov = b.total_orders * (b.aov - a.aov)
    return pd.DataFrame({
        "component": [f"GMV {int(a.order_year)}", "Order volume effect", "AOV effect", f"GMV {int(b.order_year)}"],
        "value": [a.gmv, volume, aov, b.gmv],
    })


def category_contribution(cat: pd.DataFrame) -> pd.DataFrame:
    df = cat[["category", "gmv_2023", "gmv_2024"]].copy()
    df["gmv_change"] = df.gmv_2024 - df.gmv_2023
    df["share_of_growth_pct"] = 100 * df.gmv_change / df.gmv_change.sum()
    return df.sort_values("gmv_change", ascending=False).reset_index(drop=True)


def aov_decomposition(mix: pd.DataFrame, half_kpi: pd.DataFrame, base: str, comp: str) -> pd.DataFrame:
    """
    AOV = units_per_order x net_price_per_unit, and
    net_price_per_unit = sum_c(unit_share_c x net_price_c).
    The AOV change is split into: units/order, category mix, discount depth,
    and list-price (everything else) effects.
    """
    h = half_kpi.set_index("half")
    m = mix.set_index(["half", "category"])
    b, c = m.loc[base], m.loc[comp]
    cats = b.index.union(c.index)
    b, c = b.reindex(cats).fillna(0), c.reindex(cats).fillna(0)

    s1, s2 = b.units / b.units.sum(), c.units / c.units.sum()
    p1, p2 = b.gmv / b.units, c.gmv / c.units
    d1, d2 = b.avg_discount_pct / 100, c.avg_discount_pct / 100
    g2 = p2 / (1 - d2)  # list (pre-discount) value per unit

    upo1, upo2 = b.units.sum() / h.loc[base, "orders"], c.units.sum() / h.loc[comp, "orders"]
    ppu1, ppu2 = (s1 * p1).sum(), (s2 * p2).sum()

    units_effect = (upo2 - upo1) * ppu1
    mix_effect = upo2 * ((s2 - s1) * p1).sum()
    discount_effect = upo2 * (s2 * g2 * (d1 - d2)).sum()
    rate_effect = upo2 * (s2 * (p2 - p1)).sum()
    list_price_effect = rate_effect - discount_effect

    aov1, aov2 = upo1 * ppu1, upo2 * ppu2
    out = pd.DataFrame({
        "component": [f"AOV {base}", "Units per order", "Category mix", "Discount depth", "List price / other", f"AOV {comp}"],
        "value": [aov1, units_effect, mix_effect, discount_effect, list_price_effect, aov2],
    })
    # per-category discount contribution, for the narrative
    per_cat = (upo2 * s2 * g2 * (d1 - d2)).rename("discount_effect").to_frame()
    per_cat["unit_share_change_pp"] = 100 * (s2 - s1)
    per_cat["discount_change_pp"] = 100 * (d2 - d1)
    return out, per_cat.sort_values("discount_effect")


def cancellation_attribution(q_region: pd.DataFrame, base_q: str, comp_q: str) -> pd.DataFrame:
    """Excess cancellations in comp_q vs. what base_q rates would have produced, by region."""
    p = q_region.pivot(index="region", columns="order_quarter", values=["orders", "cancelled", "cancellation_rate_pct"])
    df = pd.DataFrame({
        "orders": p[("orders", comp_q)],
        f"rate_{base_q}": p[("cancellation_rate_pct", base_q)],
        f"rate_{comp_q}": p[("cancellation_rate_pct", comp_q)],
        "actual_cancelled": p[("cancelled", comp_q)],
    })
    df["expected_cancelled"] = df.orders * df[f"rate_{base_q}"] / 100
    df["excess_cancelled"] = df.actual_cancelled - df.expected_cancelled
    df["share_of_excess_pct"] = 100 * df.excess_cancelled / df.excess_cancelled.sum()
    return df.sort_values("excess_cancelled", ascending=False).round(2).reset_index()


def product_quadrants(abc: pd.DataFrame) -> pd.DataFrame:
    """BCG-style product matrix on GMV (size) vs YoY growth."""
    df = abc.copy()
    med_gmv = df.gmv.median()
    df["yoy_growth_pct"] = df.yoy_growth_pct.fillna(0)
    growth_cut = 10.0
    df["performance_segment"] = np.select(
        [(df.gmv >= med_gmv) & (df.yoy_growth_pct >= growth_cut),
         (df.gmv >= med_gmv) & (df.yoy_growth_pct < growth_cut),
         (df.gmv < med_gmv) & (df.yoy_growth_pct >= growth_cut)],
        ["Star (high GMV, growing)", "Cash Cow (high GMV, slowing)", "Emerging (low GMV, growing)"],
        default="Underperformer (low GMV, declining)")
    return df


# ----------------------------------------------------------------------------
# Charts
# ----------------------------------------------------------------------------
def chart_monthly_trends(monthly: pd.DataFrame) -> list[Path]:
    x = pd.to_datetime(monthly.order_month)
    paths = []

    fig, axes = plt.subplots(2, 2, figsize=(13, 7.5), sharex=True)
    specs = [
        ("gmv", "Monthly GMV", inr_millions, BLUE),
        ("orders", "Monthly orders", lambda v, _: f"{v:,.0f}", BLUE),
        ("aov", "Average order value (AOV)", lambda v, _: f"₹{v:,.0f}", BLUE),
        ("cancellation_rate_pct", "Cancellation rate", lambda v, _: f"{v:.1f}%", ORANGE),
    ]
    for ax, (col, title, fmt, color) in zip(axes.flat, specs):
        ax.plot(x, monthly[col], color=color, lw=2, marker="o", ms=4)
        ax.set_title(title)
        ax.yaxis.set_major_formatter(mtick.FuncFormatter(fmt))
        ax.axvspan(pd.Timestamp("2024-07-01"), pd.Timestamp("2024-12-31"), color="#f3f2ee", zorder=0)
    axes[1, 1].annotate("Q3-2024 spike\n(South / Courier_C)", xy=(pd.Timestamp("2024-08-01"),
                        monthly.set_index("order_month").loc["2024-08", "cancellation_rate_pct"]),
                        xytext=(pd.Timestamp("2023-06-01"), monthly.cancellation_rate_pct.max() * 0.97),
                        arrowprops=dict(arrowstyle="->", color=INK_2), color=INK_2, fontsize=9)
    axes[1, 0].annotate("Fashion deep-discount\ncampaign (H2-2024)", xy=(pd.Timestamp("2024-09-01"),
                        monthly.set_index("order_month").loc["2024-09", "aov"]),
                        xytext=(pd.Timestamp("2023-01-15"), monthly.aov.max() * 0.985),
                        arrowprops=dict(arrowstyle="->", color=INK_2), color=INK_2, fontsize=9)
    fig.suptitle("Business KPI trends, Jan 2023 - Dec 2024 (shaded: H2-2024)", x=0.01, ha="left",
                 fontsize=14, fontweight="bold", color=INK)
    paths.append(_save(fig, "01_monthly_kpi_trends.png"))
    return paths


def chart_gmv_bridge(bridge: pd.DataFrame) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    vals = bridge.value.to_numpy()
    starts = [0, vals[0], vals[0] + vals[1], 0]
    colors = [GRAY, BLUE if vals[1] >= 0 else ORANGE, BLUE if vals[2] >= 0 else ORANGE, GRAY]
    heights = [vals[0], vals[1], vals[2], vals[3]]
    ax.bar(bridge.component, heights, bottom=starts, color=colors, width=0.6, edgecolor="#fcfcfb", linewidth=2)
    for i, (s, h) in enumerate(zip(starts, heights)):
        label = inr_millions(h) if i in (0, 3) else f"{'+' if h >= 0 else ''}{inr_millions(h)}"
        ax.text(i, s + h + vals[3] * 0.01, label, ha="center", va="bottom", color=INK, fontsize=10)
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(inr_millions))
    ax.set_ylim(0, vals[3] * 1.12)
    ax.set_title("GMV bridge 2023 -> 2024: growth is volume-led")
    return _save(fig, "02_gmv_bridge_yoy.png")


def chart_category(cat: pd.DataFrame) -> Path:
    df = cat.sort_values("gmv")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), sharey=True)
    axes[0].barh(df.category, df.gmv, color=BLUE, height=0.6)
    axes[0].xaxis.set_major_formatter(mtick.FuncFormatter(inr_millions))
    axes[0].set_title("GMV by category")
    axes[0].grid(axis="x"); axes[0].grid(axis="y", visible=False)
    for y, (v, s) in enumerate(zip(df.gmv, df.gmv_share_pct)):
        axes[0].text(v, y, f"  {s:.1f}%", va="center", color=INK_2, fontsize=9)
    colors = [ORANGE if g < 5 else BLUE for g in df.yoy_growth_pct]
    axes[1].barh(df.category, df.yoy_growth_pct, color=colors, height=0.6)
    axes[1].axvline(0, color=INK_2, lw=0.8)
    lo, hi = df.yoy_growth_pct.min(), df.yoy_growth_pct.max()
    axes[1].set_xlim(min(lo * 1.35, 0), hi * 1.18)
    axes[1].xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axes[1].set_title("YoY GMV growth 2024 vs 2023 (orange = <5%)")
    axes[1].grid(axis="x"); axes[1].grid(axis="y", visible=False)
    for y, v in enumerate(df.yoy_growth_pct):
        axes[1].text(v, y, f" {v:+.1f}%" if v >= 0 else f"{v:+.1f}% ", va="center",
                     ha="left" if v >= 0 else "right", color=INK_2, fontsize=9)
    return _save(fig, "03_category_performance.png")


def chart_region(region: pd.DataFrame) -> Path:
    df = region.sort_values("gmv", ascending=False)
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    axes[0].bar(df.region, df.gmv, color=BLUE, width=0.6)
    axes[0].yaxis.set_major_formatter(mtick.FuncFormatter(inr_millions))
    axes[0].set_title("GMV by region")
    axes[1].bar(df.region, df.yoy_growth_pct, color=BLUE, width=0.6)
    axes[1].yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axes[1].set_title("YoY GMV growth")
    c = [ORANGE if r == df.cancellation_rate_pct.max() else GRAY for r in df.cancellation_rate_pct]
    axes[2].bar(df.region, df.cancellation_rate_pct, color=c, width=0.6)
    axes[2].yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axes[2].set_title("Cancellation rate (highest in orange)")
    for ax, col, f in [(axes[1], "yoy_growth_pct", "{:.1f}%"), (axes[2], "cancellation_rate_pct", "{:.1f}%")]:
        for i, v in enumerate(df[col]):
            ax.text(i, v, f.format(v), ha="center", va="bottom", fontsize=9, color=INK_2)
    return _save(fig, "04_region_performance.png")


def chart_cancellation_rca(q_region: pd.DataFrame, south: pd.DataFrame, courier: pd.DataFrame) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.8), gridspec_kw={"width_ratios": [1.5, 1]})
    p = q_region.pivot(index="region", columns="order_quarter", values="cancellation_rate_pct")
    im = axes[0].imshow(p.values, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("b", SEQ_BLUE), aspect="auto")
    axes[0].set_xticks(range(p.shape[1]), p.columns, rotation=45, ha="right")
    axes[0].set_yticks(range(p.shape[0]), p.index)
    axes[0].grid(False)
    vmax = p.values.max()
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]
            axes[0].text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=8,
                         color="white" if v > vmax * 0.6 else INK)
    axes[0].set_title("Cancellation rate % by region x quarter")
    fig.colorbar(im, ax=axes[0], fraction=0.03, format=mtick.PercentFormatter(decimals=0))

    s = south[south.order_quarter == "2024-Q3"].copy()
    s["label"] = s.courier_partner + "\n" + s.payment_type
    colors = [ORANGE if cp == "Courier_C" else GRAY for cp in s.courier_partner]
    axes[1].bar(s.label, s.cancellation_rate_pct, color=colors, width=0.6)
    for i, (v, n) in enumerate(zip(s.cancellation_rate_pct, s.orders)):
        axes[1].text(i, v, f"{v:.1f}%\n(n={n})", ha="center", va="bottom", fontsize=8, color=INK_2)
    axes[1].yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axes[1].set_ylim(0, s.cancellation_rate_pct.max() * 1.25)
    c_days = courier.set_index("courier_partner").avg_delivery_days
    axes[1].set_title(f"South, Q3-2024: cancellations by courier & payment\n"
                      f"(Courier_C avg delivery {c_days['Courier_C']:.1f} days vs "
                      f"{c_days.drop('Courier_C').mean():.1f} for others)", fontsize=11)
    axes[1].tick_params(axis="x", labelsize=8)
    return _save(fig, "05_cancellation_root_cause.png")


def chart_aov_bridge(aov_bridge: pd.DataFrame) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4.6))
    vals = aov_bridge.value.to_numpy()
    running = vals[0]
    starts, heights, colors = [0], [vals[0]], [GRAY]
    for v in vals[1:-1]:
        starts.append(running if v >= 0 else running + v)
        heights.append(abs(v))
        colors.append(BLUE if v >= 0 else ORANGE)
        running += v
    starts.append(0); heights.append(vals[-1]); colors.append(GRAY)
    ax.bar(aov_bridge.component, heights, bottom=starts, color=colors, width=0.6)
    for i, (s, h, v) in enumerate(zip(starts, heights, vals)):
        txt = f"₹{v:,.0f}" if i in (0, len(vals) - 1) else f"{v:+,.0f}"
        ax.text(i, s + h, txt, ha="center", va="bottom", fontsize=9, color=INK)
    lo = min(vals[0], vals[-1]) * 0.85
    ax.set_ylim(lo, max(vals[0], vals[-1]) * 1.06)
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"₹{v:,.0f}"))
    ax.set_title(f"What moved AOV: {aov_bridge.component.iloc[0]} -> {aov_bridge.component.iloc[-1]} "
                 "(orange = drag)  [y-axis truncated]")
    return _save(fig, "06_aov_bridge.png")


def chart_rfm(rfm: pd.DataFrame) -> Path:
    seg = rfm.groupby("rfm_segment").agg(customers=("customer_id", "count"), gmv=("monetary", "sum"))
    seg["customer_pct"] = 100 * seg.customers / seg.customers.sum()
    seg["gmv_pct"] = 100 * seg.gmv / seg.gmv.sum()
    seg = seg.sort_values("gmv_pct")
    fig, ax = plt.subplots(figsize=(10, 4.6))
    y = np.arange(len(seg))
    ax.barh(y + 0.2, seg.customer_pct, height=0.38, color=GRAY, label="% of customers")
    ax.barh(y - 0.2, seg.gmv_pct, height=0.38, color=BLUE, label="% of GMV")
    ax.set_yticks(y, seg.index)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.grid(axis="x"); ax.grid(axis="y", visible=False)
    for i, (c, g) in enumerate(zip(seg.customer_pct, seg.gmv_pct)):
        ax.text(g, i - 0.2, f" {g:.1f}%", va="center", fontsize=8, color=INK_2)
        ax.text(c, i + 0.2, f" {c:.1f}%", va="center", fontsize=8, color=INK_2)
    ax.legend(loc="lower right")
    ax.set_title("RFM customer segments: share of customers vs share of GMV")
    return _save(fig, "07_rfm_segments.png")


def chart_pareto(abc: pd.DataFrame) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4.4))
    x = 100 * abc.gmv_rank / len(abc)
    ax.plot(x, abc.cum_gmv_share_pct, color=BLUE, lw=2)
    a_cut = 100 * (abc.abc_class == "A").sum() / len(abc)
    ax.axvline(a_cut, color=ORANGE, lw=1.2, ls="--")
    ax.axhline(80, color=GRAY, lw=1, ls=":")
    ax.text(a_cut + 1, 40, f"Class A: top {a_cut:.0f}% of products\n= 80% of GMV", color=INK, fontsize=9)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_xlabel("% of products (ranked by GMV)")
    ax.set_ylabel("Cumulative % of GMV")
    ax.set_title("Product Pareto curve (ABC analysis)")
    return _save(fig, "08_product_pareto.png")


def chart_cohort(cohort: pd.DataFrame) -> Path:
    p = cohort.pivot(index="cohort_month", columns="month_number", values="retention_pct")
    p = p.loc[p.index <= "2024-06", 1:12]  # cohorts with a full 6+ months of history
    fig, ax = plt.subplots(figsize=(12, 6))
    im = ax.imshow(p.values, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("b", SEQ_BLUE), aspect="auto")
    ax.set_xticks(range(p.shape[1]), [f"M{c}" for c in p.columns])
    ax.set_yticks(range(p.shape[0]), p.index)
    ax.grid(False)
    vmax = np.nanmax(p.values)
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if v > vmax * 0.6 else INK)
    fig.colorbar(im, ax=ax, fraction=0.025, format=mtick.PercentFormatter(decimals=0))
    ax.set_title("Monthly cohort retention: % of customers active N months after first order")
    return _save(fig, "09_cohort_retention.png")


# ----------------------------------------------------------------------------
def run_analysis(r: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    out["gmv_bridge"] = gmv_bridge(r["kpi_by_year"])
    out["category_contribution"] = category_contribution(r["category_performance"])
    out["aov_bridge"], out["aov_discount_by_category"] = aov_decomposition(
        r["rca_category_mix_discount_by_half"], r["rca_aov_by_half"], "2024-H1", "2024-H2")
    out["aov_bridge_yoy"], _ = aov_decomposition(
        r["rca_category_mix_discount_by_half"], r["rca_aov_by_half"], "2023-H2", "2024-H2")
    out["cancellation_attribution"] = cancellation_attribution(
        r["rca_cancellation_by_quarter_region"], "2024-Q2", "2024-Q3")
    out["product_segments"] = product_quadrants(r["product_abc"])
    rfm = r["customer_rfm"]
    out["rfm_summary"] = (rfm.groupby("rfm_segment")
                          .agg(customers=("customer_id", "count"), avg_recency_days=("recency_days", "mean"),
                               avg_frequency=("frequency", "mean"), avg_monetary=("monetary", "mean"),
                               total_gmv=("monetary", "sum"))
                          .assign(customer_pct=lambda d: 100 * d.customers / d.customers.sum(),
                                  gmv_pct=lambda d: 100 * d.total_gmv / d.total_gmv.sum())
                          .sort_values("total_gmv", ascending=False).round(2).reset_index())
    out["product_segment_summary"] = (out["product_segments"].groupby("performance_segment")
                                      .agg(products=("product_id", "count"), gmv=("gmv", "sum"),
                                           avg_growth_pct=("yoy_growth_pct", "mean"),
                                           avg_margin_pct=("gross_margin_pct", "mean"))
                                      .assign(gmv_pct=lambda d: 100 * d.gmv / d.gmv.sum())
                                      .round(2).reset_index())

    results_dir = ROOT / "outputs" / "analysis_results"
    results_dir.mkdir(parents=True, exist_ok=True)
    for k, v in out.items():
        v.to_csv(results_dir / f"{k}.csv", index=k == "aov_discount_by_category")

    chart_monthly_trends(r["monthly_kpis"])
    chart_gmv_bridge(out["gmv_bridge"])
    chart_category(r["category_performance"])
    chart_region(r["region_performance"])
    chart_cancellation_rca(r["rca_cancellation_by_quarter_region"], r["rca_cancellation_south_courier_payment"],
                           r["rca_delivery_days_by_courier"])
    chart_aov_bridge(out["aov_bridge"])
    chart_rfm(rfm)
    chart_pareto(r["product_abc"])
    chart_cohort(r["cohort_retention"])
    return out
