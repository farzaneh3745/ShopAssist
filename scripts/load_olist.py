#!/usr/bin/env python3
"""Load the Olist CSVs into SQLite (Lokesh's part, v0.1).

Usage:
    python scripts/load_olist.py --raw-dir data/raw --db data/shopassist.db

Reads the six files ShopAssist uses (Proposal §5) with pandas, cleans
them (all dates into one format, empty dates kept empty), and copies
the parts we need into SQLite. Reviews, sellers and geolocation are
skipped — ShopAssist doesn't need them.

The Olist tables are only ever *read* by the app afterwards; this
script is their only writer.

Data-quality report: the loader prints what it found, including the
known quirks from Proposal §12 — delivered orders with no delivery
date (8 in the full data), orders with no approval date (14), and
carrier dates earlier than approval dates (~1,350) — and writes the
same report to ``<db>.load_report.json`` next to the database, so a
strange rule answer can always be traced back to the source data.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backend import db as dbmod  # noqa: E402

# file -> (table, columns to keep, date columns)
FILES = {
    "olist_orders_dataset.csv": (
        "olist_orders",
        ["order_id", "customer_id", "order_status",
         "order_purchase_timestamp", "order_approved_at",
         "order_delivered_carrier_date", "order_delivered_customer_date",
         "order_estimated_delivery_date"],
        ["order_purchase_timestamp", "order_approved_at",
         "order_delivered_carrier_date", "order_delivered_customer_date",
         "order_estimated_delivery_date"],
    ),
    "olist_order_items_dataset.csv": (
        "olist_order_items",
        ["order_id", "order_item_id", "product_id", "seller_id",
         "price", "freight_value"],
        [],
    ),
    "olist_order_payments_dataset.csv": (
        "olist_order_payments",
        ["order_id", "payment_sequential", "payment_type",
         "payment_installments", "payment_value"],
        [],
    ),
    "olist_customers_dataset.csv": (
        "olist_customers",
        ["customer_id", "customer_unique_id", "customer_zip_code_prefix",
         "customer_city", "customer_state"],
        [],
    ),
    "olist_products_dataset.csv": (
        "olist_products",
        ["product_id", "product_category_name", "product_weight_g",
         "product_length_cm", "product_height_cm", "product_width_cm"],
        [],
    ),
    "product_category_name_translation.csv": (
        "product_category_name_translation",
        ["product_category_name", "product_category_name_english"],
        [],
    ),
}


def clean_dates(df: pd.DataFrame, date_cols: list[str]) -> pd.DataFrame:
    """All dates into 'YYYY-MM-DD HH:MM:SS'; empty stays empty (NaT -> None)."""
    for col in date_cols:
        df[col] = pd.to_datetime(df[col], errors="coerce")
        df[col] = df[col].dt.strftime("%Y-%m-%d %H:%M:%S")
    return df.where(pd.notnull(df), None)


def load(raw_dir: Path, db_path: Path) -> dict:
    missing = [f for f in FILES if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            "Missing CSVs in %s: %s\nDownload them from Kaggle — see data/raw/README.md"
            % (raw_dir, ", ".join(missing))
        )
    if db_path.exists():
        db_path.unlink()  # fresh build every time; the DB is derived data
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = dbmod.connect(db_path)
    dbmod.init_db(conn)

    report: dict = {"rows_loaded": {}, "data_quality": {}}
    orders = None
    for filename, (table, columns, date_cols) in FILES.items():
        df = pd.read_csv(raw_dir / filename, usecols=columns)
        df = clean_dates(df, date_cols)
        df.to_sql(table, conn, if_exists="append", index=False)
        report["rows_loaded"][table] = int(len(df))
        print(f"{table}: {len(df):,} rows")
        if table == "olist_orders":
            orders = df

    # Data-quality checks (Proposal §12) — computed, not assumed.
    if orders is not None:
        delivered = orders[orders["order_status"] == "delivered"]
        q = report["data_quality"]
        q["delivered_without_delivery_date"] = int(
            delivered["order_delivered_customer_date"].isna().sum())
        q["orders_without_approval_date"] = int(
            orders["order_approved_at"].isna().sum())
        carrier = pd.to_datetime(orders["order_delivered_carrier_date"], errors="coerce")
        approved = pd.to_datetime(orders["order_approved_at"], errors="coerce")
        q["carrier_date_before_approval_date"] = int(((carrier < approved)).sum())
        q["status_counts"] = orders["order_status"].value_counts().to_dict()
        q["note"] = (
            "Orders with missing/odd dates are not decided automatically — "
            "they go to staff (R6). See docs/rules_v1.md."
        )
    conn.commit()
    conn.close()

    report_path = db_path.with_suffix(".load_report.json")
    report_path.write_text(json.dumps(report, indent=2, default=str))
    print(f"Report written to {report_path}")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw-dir", default="data/raw")
    ap.add_argument("--db", default="data/shopassist.db")
    args = ap.parse_args()
    try:
        report = load(Path(args.raw_dir), Path(args.db))
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(report["data_quality"], indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
