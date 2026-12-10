"""Shared constants for ShopAssist v1 (Lokesh's part).

Single source of truth for the simulation date and the v1 rule
parameters, so the loader, rules engine, backend and tests can never
drift apart. Values come from docs/rules_v1.md.
"""
from __future__ import annotations

from datetime import date

# Fixed "today" (Proposal §5). All orders are 2016-2018, so the real
# date would close every return window. All "days ago" count from here.
SIMULATION_DATE: date = date(2018, 9, 1)

RULE_VERSION = "v1"

# R3/R4/R5 — return window in days after delivery.
RETURN_WINDOW_DAYS = 14
# Grey area: delivered 15-16 days ago -> ticket for staff.
GREY_AREA_END_DAYS = 16

# R1 — statuses an order can be cancelled from.
CANCELLABLE_STATUSES = frozenset(
    {"created", "approved", "invoiced", "processing"}
)
# Every status the Olist data uses.
ALL_STATUSES = frozenset(
    {
        "created",
        "approved",
        "invoiced",
        "processing",
        "shipped",
        "delivered",
        "canceled",
        "unavailable",
    }
)
# Statuses the customer can never change (R2). "canceled" is included:
# cancelling an already-cancelled order is a rejection, not a change.
# (A *duplicate* of a cancel we already carried out is different —
# that is R9 "already done", handled in backend.py, not here.)
NON_CANCELLABLE_STATUSES = ALL_STATUSES - CANCELLABLE_STATUSES
