"""
Builds the Excel KPI dashboard (outputs/Ecommerce_KPI_Dashboard.xlsx) with
native, refreshable Excel charts backed by data sheets.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "outputs" / "Ecommerce_KPI_Dashboard.xlsx"

BLUE, ORANGE, GRAY = "2A78D6", "EB6834", "B4B2AA"
HEADER_FILL = PatternFill("solid", fgColor="1C5CAB")
TILE_FILL = PatternFill("solid", fgColor="F3F2EE")
THIN = Side(style="thin", color="D9D7CF")

INR = '"₹"#,##0'
INR_M = '"₹"#,##0.0,,"M"'
PCT = '0.0"%"'
INT = "#,##0"


def _fmt_for(col: str) -> str | None:
    c = col.lower()
    if c.endswith("_pct") or c.endswith("_pp"):
        return PCT
    if c in {"aov", "avg_monetary", "net_price_per_unit", "monetary", "value", "discount_effect"}:
        return INR
    if any(k in c for k in ("gmv", "revenue", "profit", "gross_value", "discount_amount")):
        return INR
    if c in {"orders", "units", "customers", "active_customers", "cancelled", "total_orders",
             "unique_customers", "units_sold", "cohort_size", "products", "fashion_units"}:
        return INT
    return None


def write_table(ws, df: pd.DataFrame, start_row: int = 1, start_col: int = 1, title: str | None = None,
                freeze: bool = True) -> int:
    """Write a styled table; returns the header row index."""
    r = start_row
    if title:
        ws.cell(r, start_col, title).font = Font(bold=True, size=12, color="0B0B0B")
        r += 1
    for j, col in enumerate(df.columns):
        c = ws.cell(r, start_col + j, col.replace("_", " ").title())
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    header = r
    for i, row in enumerate(df.itertuples(index=False), start=1):
        for j, v in enumerate(row):
            if isinstance(v, float) and pd.isna(v):
                v = None
            c = ws.cell(r + i, start_col + j, v)
            c.border = Border(bottom=THIN)
            fmt = _fmt_for(df.columns[j])
            if fmt:
                c.number_format = fmt
    for j, col in enumerate(df.columns):
        letter = get_column_letter(start_col + j)
        width = max(len(str(col)), *(len(f"{v:,.0f}" if isinstance(v, (int, float)) and not pd.isna(v) else str(v))
                                     for v in df.iloc[:, j].head(200))) + 3
        ws.column_dimensions[letter].width = min(max(ws.column_dimensions[letter].width or 0, width), 42)
    if freeze:
        ws.freeze_panes = ws.cell(header + 1, start_col)
    return header


def _line(title, ws, cols, header, n, cat_col=1, y_fmt=None, color=BLUE, width=17, height=7.5):
    ch = LineChart()
    ch.title, ch.height, ch.width, ch.legend = title, height, width, None
    for col in cols:
        ch.add_data(Reference(ws, min_col=col, min_row=header, max_row=header + n), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=cat_col, min_row=header + 1, max_row=header + n))
    for s in ch.series:
        s.graphicalProperties.line.solidFill = color
        s.graphicalProperties.line.width = 22000
        s.smooth = False
    if y_fmt:
        ch.y_axis.numFmt = y_fmt
    ch.y_axis.majorGridlines = None
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    return ch


def _bar(title, ws, col, header, n, cat_col=1, horizontal=False, y_fmt=None, color=BLUE, width=17, height=7.5):
    ch = BarChart()
    ch.type = "bar" if horizontal else "col"
    ch.title, ch.height, ch.width, ch.legend = title, height, width, None
    ch.add_data(Reference(ws, min_col=col, min_row=header, max_row=header + n), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=cat_col, min_row=header + 1, max_row=header + n))
    ch.series[0].graphicalProperties.solidFill = color
    ch.series[0].graphicalProperties.line.noFill = True
    ch.gapWidth = 60
    if y_fmt:
        ch.y_axis.numFmt = y_fmt
    ch.y_axis.majorGridlines = None
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    return ch


def build_workbook(r: dict[str, pd.DataFrame], a: dict[str, pd.DataFrame], out_path: Path = OUT_PATH) -> Path:
    wb = Workbook()
    dash = wb.active
    dash.title = "Dashboard"
    dash.sheet_view.showGridLines = False

    # ---------------- data sheets ----------------
    sheets = {
        "Monthly_Trend": (r["monthly_kpis"], "Monthly KPIs"),
        "Category": (r["category_performance"], "Category performance"),
        "Region": (r["region_performance"], "Regional performance"),
        "Payment": (r["payment_method_performance"], "Payment method performance"),
        "Top_Products": (r["top_products"], "Top 15 products by GMV"),
        "Customer_Segments": (a["rfm_summary"], "RFM customer segments"),
        "Product_Segments": (a["product_segment_summary"], "Product performance segments"),
        "Product_ABC": (a["product_segments"], "Product ABC + performance classification"),
        "Repeat_Purchase": (r["repeat_purchase"], "Repeat purchase distribution"),
    }
    headers = {}
    for name, (df, title) in sheets.items():
        ws = wb.create_sheet(name)
        ws.sheet_view.showGridLines = False
        headers[name] = write_table(ws, df, title=title)

    # Root-cause sheet with several stacked tables
    rc = wb.create_sheet("Root_Cause")
    rc.sheet_view.showGridLines = False
    row = 1
    blocks = [
        (a["gmv_bridge"], "1. GMV bridge 2023 -> 2024 (volume vs AOV effect)"),
        (a["category_contribution"], "2. Contribution to GMV growth by category"),
        (a["aov_bridge"], "3. AOV bridge 2024-H1 -> 2024-H2"),
        (a["aov_bridge_yoy"], "4. AOV bridge 2023-H2 -> 2024-H2 (YoY, same season)"),
        (a["aov_discount_by_category"].reset_index(), "5. AOV discount drag by category (2024-H1 -> H2)"),
        (a["cancellation_attribution"], "6. Excess cancellations Q3-2024 vs Q2-2024 rates, by region"),
        (r["rca_cancellation_south_courier_payment"], "7. South region: cancellation by courier x payment type"),
        (r["rca_delivery_days_by_courier"], "8. Delivery speed vs cancellations by courier"),
    ]
    for df, title in blocks:
        write_table(rc, df.round(2), start_row=row, title=title, freeze=False)
        row += len(df) + 4

    # Cohort matrix with a color scale
    co = wb.create_sheet("Cohort_Retention")
    co.sheet_view.showGridLines = False
    piv = r["cohort_retention"].pivot(index="cohort_month", columns="month_number", values="retention_pct")
    piv.columns = [f"M{c}" for c in piv.columns]
    piv = piv.reset_index()
    h = write_table(co, piv, title="Cohort retention % (first-order month x months since)")
    last = get_column_letter(piv.shape[1])
    co.conditional_formatting.add(f"C{h + 1}:{last}{h + len(piv)}",
                                  ColorScaleRule(start_type="min", start_color="FFFFFF",
                                                 end_type="max", end_color="2A78D6"))

    # ---------------- Dashboard ----------------
    k = r["kpi_overall"].iloc[0]
    ky = r["kpi_by_year"].set_index("order_year")
    dash["B2"] = "E-Commerce Business Performance Dashboard"
    dash["B2"].font = Font(bold=True, size=20, color="0B0B0B")
    dash["B3"] = (f"{int(k.total_orders):,} orders | {int(k.unique_customers):,} customers | "
                  "Jan 2023 - Dec 2024 | Source: SQL KPI layer (outputs/sql_results)")
    dash["B3"].font = Font(size=10, color="52514E")

    def yoy(col):
        return 100 * (ky.loc[2024, col] - ky.loc[2023, col]) / ky.loc[2023, col]

    tiles = [
        ("GMV", k.gmv, INR_M, f"{yoy('gmv'):+.1f}% YoY"),
        ("Net Revenue", k.net_revenue, INR_M, f"{yoy('net_revenue'):+.1f}% YoY"),
        ("Orders", k.total_orders, INT, f"{yoy('total_orders'):+.1f}% YoY"),
        ("Avg Order Value", k.aov, INR, f"{yoy('aov'):+.1f}% YoY"),
        ("Cancellation Rate", k.cancellation_rate_pct, PCT,
         f"{ky.loc[2024, 'cancellation_rate_pct'] - ky.loc[2023, 'cancellation_rate_pct']:+.2f} pp YoY"),
        ("Return Rate", k.return_rate_pct, PCT,
         f"{ky.loc[2024, 'return_rate_pct'] - ky.loc[2023, 'return_rate_pct']:+.2f} pp YoY"),
    ]
    for i, (label, value, fmt, delta) in enumerate(tiles):
        col = 2 + i * 3
        dash.merge_cells(start_row=5, start_column=col, end_row=5, end_column=col + 1)
        dash.merge_cells(start_row=6, start_column=col, end_row=6, end_column=col + 1)
        dash.merge_cells(start_row=7, start_column=col, end_row=7, end_column=col + 1)
        for rr in (5, 6, 7):
            for cc in (col, col + 1):
                dash.cell(rr, cc).fill = TILE_FILL
        c = dash.cell(5, col, label); c.font = Font(size=10, color="52514E")
        c = dash.cell(6, col, float(value)); c.number_format = fmt; c.font = Font(size=18, bold=True, color="0B0B0B")
        bad = ("Cancellation" in label or "Return" in label) and delta.startswith("+")
        c = dash.cell(7, col, delta); c.font = Font(size=9, color=ORANGE if bad else "1C5CAB")
        for rr in (5, 6, 7):
            dash.cell(rr, col).alignment = Alignment(horizontal="center")
    for col in range(1, 20):
        dash.column_dimensions[get_column_letter(col)].width = 9.5
    dash.column_dimensions["A"].width = 2

    mt, n_m = wb["Monthly_Trend"], len(r["monthly_kpis"])
    hm = headers["Monthly_Trend"]
    cols = {c: i + 1 for i, c in enumerate(r["monthly_kpis"].columns)}
    dash.add_chart(_line("Monthly GMV", mt, [cols["gmv"]], hm, n_m, y_fmt=INR_M), "B9")
    dash.add_chart(_line("Monthly Orders", mt, [cols["orders"]], hm, n_m, y_fmt=INT), "K9")
    dash.add_chart(_line("Average Order Value", mt, [cols["aov"]], hm, n_m, y_fmt=INR), "B25")
    dash.add_chart(_line("Cancellation Rate %", mt, [cols["cancellation_rate_pct"]], hm, n_m,
                         y_fmt='0.0', color=ORANGE), "K25")

    cat, n_c = wb["Category"], len(r["category_performance"])
    cc = {c: i + 1 for i, c in enumerate(r["category_performance"].columns)}
    dash.add_chart(_bar("GMV by Category", cat, cc["gmv"], headers["Category"], n_c, horizontal=True,
                        y_fmt=INR_M), "B41")
    dash.add_chart(_bar("YoY Growth % by Category", cat, cc["yoy_growth_pct"], headers["Category"], n_c,
                        horizontal=True, y_fmt='0.0'), "K41")

    reg, n_r = wb["Region"], len(r["region_performance"])
    rcol = {c: i + 1 for i, c in enumerate(r["region_performance"].columns)}
    dash.add_chart(_bar("GMV by Region", reg, rcol["gmv"], headers["Region"], n_r, y_fmt=INR_M), "B57")
    dash.add_chart(_bar("Cancellation Rate % by Region", reg, rcol["cancellation_rate_pct"], headers["Region"],
                        n_r, y_fmt='0.0', color=ORANGE), "K57")

    seg, n_s = wb["Customer_Segments"], len(a["rfm_summary"])
    scol = {c: i + 1 for i, c in enumerate(a["rfm_summary"].columns)}
    dash.add_chart(_bar("GMV Share % by RFM Segment", seg, scol["gmv_pct"], headers["Customer_Segments"], n_s,
                        horizontal=True, y_fmt='0.0'), "B73")
    pay, n_p = wb["Payment"], len(r["payment_method_performance"])
    pcol = {c: i + 1 for i, c in enumerate(r["payment_method_performance"].columns)}
    dash.add_chart(_bar("Cancellation Rate % by Payment Method", pay, pcol["cancellation_rate_pct"],
                        headers["Payment"], n_p, horizontal=True, y_fmt='0.0', color=GRAY), "K73")

    # KPI definitions sheet
    d = wb.create_sheet("KPI_Definitions")
    defs = pd.DataFrame([
        ("GMV", "Sum of quantity x unit price x (1 - discount) across all placed orders"),
        ("Net Revenue", "GMV of Delivered orders only (excludes cancelled and returned)"),
        ("Gross Profit", "Net Revenue - cost of goods sold for delivered orders"),
        ("AOV", "GMV / number of orders"),
        ("Cancellation Rate", "Cancelled orders / total orders"),
        ("Return Rate", "Returned orders / non-cancelled orders"),
        ("Avg Discount %", "Discount amount / pre-discount gross value"),
        ("RFM", "Recency, Frequency, Monetary scores (1-5, NTILE) on non-cancelled orders"),
        ("ABC Class", "A = products making the top 80% of GMV, B = next 15%, C = last 5%"),
    ], columns=["kpi", "definition"])
    write_table(d, defs, title="KPI definitions")
    d.column_dimensions["B"].width = 90

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path
