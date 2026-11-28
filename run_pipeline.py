"""
End-to-end pipeline:
    1. Generate the synthetic dataset           -> data/raw/*.csv
    2. Load into SQLite + data-quality checks   -> data/ecommerce.db
    3. Run all SQL KPI / RCA / segmentation      -> outputs/sql_results/*.csv
    4. Python root-cause analysis + charts       -> outputs/analysis_results, outputs/charts
    5. Excel KPI dashboard                       -> outputs/Ecommerce_KPI_Dashboard.xlsx

Usage:  python run_pipeline.py [--skip-generate]
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from analysis import run_analysis  # noqa: E402
from excel_dashboard import build_workbook  # noqa: E402
from generate_data import generate  # noqa: E402
from sql_runner import RAW_DIR, build_database, run_all_queries, validate  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-generate", action="store_true", help="reuse existing data/raw CSVs")
    args = ap.parse_args()
    t0 = time.time()

    if not args.skip_generate or not (RAW_DIR / "orders.csv").exists():
        print("[1/5] Generating dataset ...")
        for name, df in generate(RAW_DIR).items():
            print(f"  {name:<12} {len(df):>8,} rows")
    else:
        print("[1/5] Reusing existing dataset")

    print("[2/5] Building SQLite database + data-quality checks ...")
    con = build_database()
    validate(con)

    print("[3/5] Running SQL queries ...")
    results = run_all_queries(con)
    con.close()

    print("[4/5] Python analysis + charts ...")
    analysis = run_analysis(results)

    print("[5/5] Building Excel dashboard ...")
    path = build_workbook(results, analysis)
    print(f"  saved {path.relative_to(Path(__file__).resolve().parent)}")

    k = results["kpi_overall"].iloc[0]
    print(f"\nDone in {time.time() - t0:.1f}s | orders={int(k.total_orders):,} GMV=₹{k.gmv / 1e6:,.1f}M "
          f"AOV=₹{k.aov:,.0f} cancel={k.cancellation_rate_pct:.2f}%")


if __name__ == "__main__":
    main()
