"""Draft scenarios 21-50 for ShopAssist v0.2 (50-scenario harness).

These 30 rows are derived directly from docs/rules_v1.md (R1-R10) to
unblock the harness while Sharani's own 30 are pending. They are NOT
Sharani's scenarios: swap this CSV for hers (same columns) when it
arrives and the harness runs unchanged.

Run from the repo root:
    python -m pytest tests/test_scenarios_21_50.py -q
"""
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest


from backend.config import SIMULATION_DATE  # noqa: E402
from backend.rules import decide_cancel, decide_return  # noqa: E402

ROWS = list(csv.DictReader(
    open(Path(__file__).parent / "scenarios" / "scenarios_21_50_draft.csv")))
assert len(ROWS) == 30
assert [r["id"] for r in ROWS] == [str(i) for i in range(21, 51)]


def yes(v: str) -> bool:
    return v.strip().lower() == "yes"


@pytest.mark.parametrize("sc", ROWS, ids=[r["id"] for r in ROWS])
def test_scenario_21_50(sc):
    if sc["action"] == "cancel":
        d = decide_cancel(
            order_exists=yes(sc["order_exists"]),
            is_owner=yes(sc["is_owner"]),
            status=sc["status"],
            already_cancelled_by_me=yes(sc["already_done"]),
        )
    else:
        days = sc["days_since_delivery"].strip()
        delivered_on = (SIMULATION_DATE - timedelta(days=int(days))
                        if days else None)
        d = decide_return(
            order_exists=yes(sc["order_exists"]),
            is_owner=yes(sc["is_owner"]),
            status=sc["status"],
            delivered_on=delivered_on,
            already_returned_by_me=yes(sc["already_done"]),
            disputed=yes(sc["disputed"]),
        )
    assert d.outcome == sc["expected_outcome"], f"scenario {sc['id']}: {d}"
    assert d.rule_id == sc["expected_rule"], f"scenario {sc['id']}: {d}"
