#!/usr/bin/env python3
"""Build a small demo/test DB from the v0.1 scenarios (Lokesh's part).

Usage:
    python scripts/seed_demo_db.py --db data/demo.db

The full Olist download is 126 MB and needs a Kaggle account, so the
tests and the demo must not depend on it. This script seeds exactly the
orders in tests/scenarios/scenarios_v1.csv — real Olist order IDs, with
statuses and delivery dates chosen so each scenario's starting state
matches the file (e.g. "delivered 5 days ago" = 2018-08-27, five days
before the simulation date 2018-09-01).

Ownership: every scenario order belongs to demo customer1
(cust_demo_001) except the two unauthorised cases, which belong to
customer2 (cust_demo_002) — scenarios 18 and 20.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backend import db as dbmod  # noqa: E402

OWNER = "cust_demo_001"
OTHER = "cust_demo_002"

# order_id -> (status, delivered_customer_date, carrier_date,
#              estimated_delivery_date, owner)
ORDERS = {
    # shipped, estimate passed -> late (scenarios 1, 3, 12, 14, 19)
    "ee64d42b8cf066f35eac1cf57de1aa85": (
        "shipped", None, "2018-08-25 10:00:00", "2018-08-20 00:00:00", OWNER),
    # processing (scenarios 4, 15, 16)
    "15bed8e2fec7fdbadb186b57c46c92f2": (
        "processing", None, None, "2018-09-05 00:00:00", OWNER),
    # approved (scenario 5)
    "a2e4c44360b4a57bdff22f3a4630c173": (
        "approved", None, None, "2018-09-06 00:00:00", OWNER),
    # delivered 5 days ago (scenario 6)
    "4c217e3cc24f803307dea7d619377def": (
        "delivered", "2018-08-27 10:00:00", "2018-08-25 10:00:00",
        "2018-08-28 00:00:00", OWNER),
    # delivered 14 days ago — last day of the window (scenario 7)
    "47770eb9100c2d0c44946d9cf07ec65d": (
        "delivered", "2018-08-18 10:00:00", "2018-08-16 10:00:00",
        "2018-08-19 00:00:00", OWNER),
    # delivered 15 days ago — grey area (scenarios 8, 9)
    "f419e615bbdeb34741d4bdd661ff8599": (
        "delivered", "2018-08-17 10:00:00", "2018-08-15 10:00:00",
        "2018-08-18 00:00:00", OWNER),
    "b5ae10bf67afb6e14718789096f22787": (
        "delivered", "2018-08-17 10:00:00", "2018-08-15 10:00:00",
        "2018-08-18 00:00:00", OWNER),
    # delivered, but NO delivery date — R6 (scenario 10)
    "2d1e2d5bf4dc7227b3bfebb81328c15f": (
        "delivered", None, "2018-08-20 10:00:00", "2018-08-25 00:00:00", OWNER),
    # delivered 20 days ago — too late (scenario 11)
    "dc05a07c0cc70e26e10e274313034ad3": (
        "delivered", "2018-08-12 10:00:00", "2018-08-10 10:00:00",
        "2018-08-13 00:00:00", OWNER),
    # delivered (cancel must be rejected, scenario 13)
    "fb4d41fc71d5a2350b182caae19fbd37": (
        "delivered", "2018-08-29 10:00:00", "2018-08-27 10:00:00",
        "2018-08-30 00:00:00", OWNER),
    # already canceled in Olist (scenario 17 — R2, not R9)
    "1b9ecfe83cdc259250e1a8aca174f0ad": (
        "canceled", None, None, "2018-08-20 00:00:00", OWNER),
    # someone else's order (scenario 18)
    "714fb133a6730ab81fa1d3c1b2007291": (
        "shipped", None, "2018-08-28 10:00:00", "2018-09-10 00:00:00", OTHER),
    # someone else's order, processing (scenario 20)
    "d3c8851a6651eeff2f73b0e011ac45d0": (
        "processing", None, None, "2018-09-07 00:00:00", OTHER),
}


def seed(db_path: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = dbmod.connect(db_path)
    dbmod.init_db(conn)
    for i, (order_id, (status, delivered, carrier, estimated, owner)) in enumerate(
        ORDERS.items()
    ):
        customer_id = f"demo_cust_{owner[-3:]}_{i}"
        conn.execute(
            "INSERT INTO olist_customers (customer_id, customer_unique_id,"
            " customer_zip_code_prefix, customer_city, customer_state)"
            " VALUES (?, ?, ?, ?, ?)",
            (customer_id, owner, "01000", "Sao Paulo", "SP"),
        )
        conn.execute(
            "INSERT INTO olist_orders (order_id, customer_id, order_status,"
            " order_purchase_timestamp, order_approved_at,"
            " order_delivered_carrier_date, order_delivered_customer_date,"
            " order_estimated_delivery_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (order_id, customer_id, status, "2018-08-10 09:00:00",
             "2018-08-11 09:00:00", carrier, delivered, estimated),
        )
        conn.execute(
            "INSERT INTO olist_order_payments (order_id, payment_sequential,"
            " payment_type, payment_installments, payment_value)"
            " VALUES (?, 1, 'credit_card', 1, 99.0)",
            (order_id,),
        )
        conn.execute(
            "INSERT INTO olist_order_items (order_id, order_item_id, product_id,"
            " seller_id, price, freight_value) VALUES (?, 1, 'demo_prod',"
            " 'demo_seller', 99.0, 10.0)",
            (order_id,),
        )
    conn.commit()
    conn.close()
    print(f"Seeded {len(ORDERS)} scenario orders into {db_path}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default="data/demo.db")
    args = ap.parse_args()
    seed(Path(args.db))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
