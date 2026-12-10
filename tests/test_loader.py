"""Loader tests (Lokesh): the Olist loader on tiny synthetic CSVs —
dates cleaned, empty dates kept empty, data-quality quirks counted.
"""
import json
from pathlib import Path

import pandas as pd

from load_olist import FILES, load


def write_csvs(raw_dir: Path):
    raw_dir.mkdir(parents=True, exist_ok=True)
    orders = pd.DataFrame([
        {"order_id": "o1", "customer_id": "c1", "order_status": "delivered",
         "order_purchase_timestamp": "2018-08-01 10:00:00",
         "order_approved_at": "2018-08-02 10:00:00",
         "order_delivered_carrier_date": "2018-08-05 10:00:00",
         "order_delivered_customer_date": "2018-08-07 10:00:00",
         "order_estimated_delivery_date": "2018-08-08 00:00:00"},
        # delivered, no delivery date (R6 case); carrier before approval
        {"order_id": "o2", "customer_id": "c1", "order_status": "delivered",
         "order_purchase_timestamp": "2018-08-01 10:00:00",
         "order_approved_at": "2018-08-05 10:00:00",
         "order_delivered_carrier_date": "2018-08-03 10:00:00",
         "order_delivered_customer_date": "",
         "order_estimated_delivery_date": "2018-08-08 00:00:00"},
        {"order_id": "o3", "customer_id": "c2", "order_status": "processing",
         "order_purchase_timestamp": "2018-08-20 10:00:00",
         "order_approved_at": "",
         "order_delivered_carrier_date": "",
         "order_delivered_customer_date": "",
         "order_estimated_delivery_date": "2018-09-05 00:00:00"},
    ])
    orders.to_csv(raw_dir / "olist_orders_dataset.csv", index=False)
    pd.DataFrame([{"order_id": "o1", "order_item_id": 1, "product_id": "p1",
                   "seller_id": "s1", "price": 10.0, "freight_value": 2.0}]).to_csv(
        raw_dir / "olist_order_items_dataset.csv", index=False)
    pd.DataFrame([{"order_id": "o1", "payment_sequential": 1,
                   "payment_type": "credit_card", "payment_installments": 1,
                   "payment_value": 12.0}]).to_csv(
        raw_dir / "olist_order_payments_dataset.csv", index=False)
    pd.DataFrame([
        {"customer_id": "c1", "customer_unique_id": "u1",
         "customer_zip_code_prefix": "01000", "customer_city": "Sao Paulo",
         "customer_state": "SP"},
        {"customer_id": "c2", "customer_unique_id": "u2",
         "customer_zip_code_prefix": "02000", "customer_city": "Rio",
         "customer_state": "RJ"},
    ]).to_csv(raw_dir / "olist_customers_dataset.csv", index=False)
    pd.DataFrame([{"product_id": "p1", "product_category_name": "beleza",
                   "product_weight_g": 100, "product_length_cm": 10,
                   "product_height_cm": 5, "product_width_cm": 5}]).to_csv(
        raw_dir / "olist_products_dataset.csv", index=False)
    pd.DataFrame([{"product_category_name": "beleza",
                   "product_category_name_english": "health_beauty"}]).to_csv(
        raw_dir / "product_category_name_translation.csv", index=False)


def test_load_tiny_csvs(tmp_path):
    raw_dir, db_path = tmp_path / "raw", tmp_path / "shop.db"
    write_csvs(raw_dir)
    report = load(raw_dir, db_path)
    assert report["rows_loaded"]["olist_orders"] == 3
    assert report["data_quality"]["delivered_without_delivery_date"] == 1
    assert report["data_quality"]["orders_without_approval_date"] == 1
    assert report["data_quality"]["carrier_date_before_approval_date"] == 1
    assert report["data_quality"]["status_counts"]["delivered"] == 2
    assert (tmp_path / "shop.load_report.json").exists()
    # Empty dates stayed empty in the DB.
    import sqlite3
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT order_delivered_customer_date FROM olist_orders"
        " WHERE order_id = 'o2'").fetchone()
    assert row[0] is None


def test_load_missing_csvs_fails_cleanly(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        load(tmp_path / "empty", tmp_path / "shop.db")
