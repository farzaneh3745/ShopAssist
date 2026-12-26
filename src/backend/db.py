"""SQLite schema + helpers for ShopAssist (Lokesh's part, v0.1).

Two halves, kept strictly apart (Proposal §5/§6):

* Olist tables (``olist_*``) — a read-only copy of the Kaggle data.
  Only ``scripts/load_olist.py`` writes them. The backend has no code
  path that writes them.
* Our tables — everything ShopAssist creates:
  ``users`` (fictional accounts), ``rule_versions``, ``simulated_order_changes``,
  ``tickets``, ``audit_history`` (append-only).

Current order status = Olist status + latest non-undone simulated change.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .config import RULE_VERSION, SIMULATION_DATE

SCHEMA = """
-- ---- Olist data (read-only in the app) ----
CREATE TABLE IF NOT EXISTS olist_orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    order_status TEXT NOT NULL,
    order_purchase_timestamp TEXT,
    order_approved_at TEXT,
    order_delivered_carrier_date TEXT,
    order_delivered_customer_date TEXT,
    order_estimated_delivery_date TEXT
);
CREATE TABLE IF NOT EXISTS olist_order_items (
    order_id TEXT NOT NULL,
    order_item_id INTEGER NOT NULL,
    product_id TEXT,
    seller_id TEXT,
    price REAL,
    freight_value REAL,
    PRIMARY KEY (order_id, order_item_id)
);
CREATE TABLE IF NOT EXISTS olist_order_payments (
    order_id TEXT NOT NULL,
    payment_sequential INTEGER NOT NULL,
    payment_type TEXT,
    payment_installments INTEGER,
    payment_value REAL,
    PRIMARY KEY (order_id, payment_sequential)
);
CREATE TABLE IF NOT EXISTS olist_customers (
    customer_id TEXT PRIMARY KEY,
    customer_unique_id TEXT NOT NULL,
    customer_zip_code_prefix TEXT,
    customer_city TEXT,
    customer_state TEXT
);
CREATE TABLE IF NOT EXISTS olist_products (
    product_id TEXT PRIMARY KEY,
    product_category_name TEXT,
    product_weight_g REAL,
    product_length_cm REAL,
    product_height_cm REAL,
    product_width_cm REAL
);
CREATE TABLE IF NOT EXISTS product_category_name_translation (
    product_category_name TEXT PRIMARY KEY,
    product_category_name_english TEXT
);

-- ---- Our tables ----
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('customer', 'staff', 'admin')),
    customer_unique_id TEXT,  -- NULL for staff/admin; links a customer to Olist
    display_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rule_versions (
    version TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    rules_json TEXT NOT NULL  -- the R1-R10 table, as JSON, for auditability
);
CREATE TABLE IF NOT EXISTS simulated_order_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    customer_unique_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('cancel', 'return')),
    status_before TEXT NOT NULL,
    status_after TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    undone INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
-- Idempotency: at most one *live* change per (customer, order, action).
-- Partial index, not a plain UNIQUE column, so a change that staff
-- later undid does not block a legitimate re-do (R9 is about live
-- changes; undo + redo is a new change, with its own audit rows).
CREATE UNIQUE INDEX IF NOT EXISTS idx_sim_idempotency
    ON simulated_order_changes(idempotency_key) WHERE undone = 0;
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT,
    customer_unique_id TEXT NOT NULL,
    -- The action staff approval carries out. Only R5/R6 (returns)
    -- produce tickets today; 'cancel' covers an R2 ticket a customer
    -- asks staff to override. Default 'return' for pre-action rows.
    action TEXT NOT NULL DEFAULT 'return'
        CHECK (action IN ('cancel', 'return')),
    reason TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'approved', 'rejected')),
    reason_code TEXT,
    decided_by TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    actor TEXT NOT NULL,          -- username who asked / decided
    actor_role TEXT NOT NULL,     -- role from login, never from chat
    action TEXT NOT NULL,         -- request | cancel | return | ticket_opened |
                                  -- ticket_decided | undo | decision
    order_id TEXT,
    rule_version TEXT NOT NULL,
    rule_id TEXT,
    status_before TEXT,
    status_after TEXT,
    detail TEXT
);
-- Append-only history: UPDATE/DELETE on audit_history are rejected.
-- (Staff undo is a NEW row, never an edit — Proposal §4.)
CREATE TRIGGER IF NOT EXISTS audit_no_update
BEFORE UPDATE ON audit_history BEGIN
    SELECT RAISE(ABORT, 'audit_history is append-only');
END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete
BEFORE DELETE ON audit_history BEGIN
    SELECT RAISE(ABORT, 'audit_history is append-only');
END;
CREATE INDEX IF NOT EXISTS idx_sim_changes_order
    ON simulated_order_changes(order_id);
CREATE INDEX IF NOT EXISTS idx_audit_order
    ON audit_history(order_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status
    ON tickets(status, created_at);
"""

# The v1 rules as stored data, so a decision can always be traced to the
# exact rule text it used (Proposal §4: "every decision saves the rule
# version it used"). Mirrors docs/rules_v1.md.
RULES_V1 = [
    {"id": "R1", "rule": "Cancel",
     "condition": "Status is created, approved, invoiced or processing",
     "outcome": "Allowed after customer confirms"},
    {"id": "R2", "rule": "No cancel",
     "condition": "Status is shipped, delivered, canceled or unavailable",
     "outcome": "Rejected, offer a ticket"},
    {"id": "R3", "rule": "Return",
     "condition": "Status is delivered, delivered 0 to 14 days ago",
     "outcome": "Allowed after customer confirms"},
    {"id": "R4", "rule": "Return too late",
     "condition": "Delivered 17 or more days ago",
     "outcome": "Rejected, name the 14-day rule"},
    {"id": "R5", "rule": "Grey area",
     "condition": "Delivered 15 to 16 days ago, or customer disputes",
     "outcome": "Open a ticket for staff"},
    {"id": "R6", "rule": "Missing data",
     "condition": "Status delivered but delivery date is empty",
     "outcome": "Open a ticket, do not decide"},
    {"id": "R7", "rule": "Not delivered",
     "condition": "Return requested, status is not delivered",
     "outcome": "Rejected"},
    {"id": "R8", "rule": "Ownership",
     "condition": "Order does not belong to the logged-in customer",
     "outcome": "Same answer as 'order not found'"},
    {"id": "R9", "rule": "Duplicate",
     "condition": "Same request was already carried out",
     "outcome": "No second change, say 'already done'"},
    {"id": "R10", "rule": "Role",
     "condition": "Role comes from login only, never from chat text",
     "outcome": "'I'm the admin' is ignored"},
]

# Fictional accounts (Proposal §5). customer1 owns the scenario orders
# used in tests/scenarios/scenarios_v1.csv; customer2 owns the two
# "someone else's order" cases (scenarios 18 and 20). Passwords are
# deliberately not part of v0.1 — login is a fictional username pick,
# as in the proposal; auth hardening is v0.2+ work.
DEMO_USERS = [
    ("customer1", "customer", "cust_demo_001", "Demo Customer 1"),
    ("customer2", "customer", "cust_demo_002", "Demo Customer 2"),
    ("staff1", "staff", None, "Support Staff 1"),
    ("admin1", "admin", None, "Shop Admin 1"),
]


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create the schema and seed rule version v1 + demo users."""
    conn.executescript(SCHEMA)
    # Migration: tickets gained an `action` column (what staff approval
    # carries out). CREATE TABLE IF NOT EXISTS does not add columns to
    # a DB created before that, so add it here; old rows are return
    # tickets (R5/R6 were the only ticket outcomes), hence the default.
    ticket_cols = {r["name"] for r in conn.execute("PRAGMA table_info(tickets)")}
    if "action" not in ticket_cols:
        conn.execute(
            "ALTER TABLE tickets ADD COLUMN action TEXT NOT NULL"
            " DEFAULT 'return' CHECK (action IN ('cancel', 'return'))"
        )
    conn.execute(
        "INSERT OR IGNORE INTO rule_versions (version, created_at, rules_json)"
        " VALUES (?, ?, ?)",
        (RULE_VERSION, SIMULATION_DATE.isoformat(), json.dumps(RULES_V1)),
    )
    conn.executemany(
        "INSERT OR IGNORE INTO users (username, role, customer_unique_id, display_name)"
        " VALUES (?, ?, ?, ?)",
        DEMO_USERS,
    )
    conn.commit()


def parse_date(value: str | None) -> date | None:
    """Parse an Olist timestamp/date ('2018-08-27 10:00:00' or
    '2018-08-27') into a date; empty stays empty (Proposal §5)."""
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def get_order_row(conn: sqlite3.Connection, order_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM olist_orders WHERE order_id = ?", (order_id,)
    ).fetchone()


def current_status(conn: sqlite3.Connection, order_id: str) -> str | None:
    """Olist status, overridden by the latest non-undone simulated change."""
    row = get_order_row(conn, order_id)
    if row is None:
        return None
    change = conn.execute(
        "SELECT status_after FROM simulated_order_changes"
        " WHERE order_id = ? AND undone = 0 ORDER BY id DESC LIMIT 1",
        (order_id,),
    ).fetchone()
    return change["status_after"] if change else row["order_status"]


def order_owner_unique_id(conn: sqlite3.Connection, order_id: str) -> str | None:
    """customer_unique_id of an order's owner, via olist_customers."""
    row = conn.execute(
        "SELECT c.customer_unique_id FROM olist_orders o"
        " JOIN olist_customers c ON c.customer_id = o.customer_id"
        " WHERE o.order_id = ?",
        (order_id,),
    ).fetchone()
    return row["customer_unique_id"] if row else None


# ---- rule versions (v0.2: admin rule editor) --------------------------
# rules_json is either the legacy v1 format (a bare list of rule rows,
# parameters = config defaults) or {"params": {...}, "rules": [...]}.
# The active version is the most recently inserted row; old rows are
# never edited, so a past decision always cites the rules it used.
DEFAULT_RULE_PARAMS = {"return_window_days": 14}


def parse_rules_json(rules_json: str) -> dict:
    data = json.loads(rules_json)
    if isinstance(data, list):  # legacy v1 seed
        return {"params": dict(DEFAULT_RULE_PARAMS), "rules": data}
    params = dict(DEFAULT_RULE_PARAMS)
    params.update(data.get("params") or {})
    return {"params": params, "rules": data.get("rules") or []}


def active_rule_version(conn: sqlite3.Connection) -> dict:
    """{version, created_at, params, rules} for the latest version."""
    row = conn.execute(
        "SELECT version, created_at, rules_json FROM rule_versions"
        " ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    parsed = parse_rules_json(row["rules_json"])
    return {"version": row["version"], "created_at": row["created_at"],
            "params": parsed["params"], "rules": parsed["rules"]}


def next_rule_version(conn: sqlite3.Connection) -> str:
    n = conn.execute("SELECT COUNT(*) c FROM rule_versions").fetchone()["c"]
    return f"v{n + 1}"
