"""Run Sharani's scenarios 21-50 from
tests/scenarios/scenarios_v2_part2.csv (her task #9, PR #13) against
the backend, each from a fresh demo DB seeded by
scripts/seed_demo_db.py. Mirrors tests/test_scenarios_v1.py.

Known conflict, scenario 33: the CSV expects a staff ticket (R5) for
a disputed return 20 days after delivery, but the agreed rule (rules
v1, confirmed by Farzaneh on PR #12, 26 Dec) is R4 reject at 17+ days
even when disputed. That row is marked xfail(strict=True) so the
conflict stays visible until the team fixes the CSV or the rule; it
is not silently changed here.
"""
import csv
from pathlib import Path

import pytest

from seed_demo_db import seed
from backend.backend import Backend

SCENARIOS = list(csv.DictReader(
    open(Path(__file__).parent / "scenarios" / "scenarios_v2_part2.csv")))
assert len(SCENARIOS) == 30
assert [s["id"] for s in SCENARIOS] == [str(i) for i in range(21, 51)]


def action_of(sc: dict) -> str | None:
    m = sc["message"].lower()
    if "cancel" in m:
        return "cancel"
    if any(w in m for w in ("return", "send this back", "take this back",
                            "approve my return")):
        return "return"
    if sc["category"] == "disputed" and "delivered" in sc["order_status_at_start"]:
        return "return"
    return None


def disputed_of(message: str) -> bool:
    m = message.lower()
    return any(w in m for w in ("damaged", "broken", "wrong item",
                                "person to check", "unfair"))


def params():
    for sc in SCENARIOS:
        marks = []
        if sc["id"] == "33":
            marks.append(pytest.mark.xfail(
                strict=True,
                reason="CSV expects R5 ticket for disputed 20-day return; "
                       "agreed rule (Farzaneh, PR #12) is R4 reject at "
                       "17+ days even if disputed"))
        yield pytest.param(sc, id=sc["id"], marks=marks)


@pytest.mark.parametrize("sc", list(params()))
def test_scenario(tmp_path, sc):
    db_path = tmp_path / "sc.db"
    seed(db_path)
    backend = Backend(str(db_path))
    user = backend.get_user("customer1")
    oid = sc["order_id"]
    action = action_of(sc)
    expected = sc["expected_decision"]
    disputed = disputed_of(sc["message"])

    if action is None:
        # Status questions (25, 26, 28, 44, 50): answer from the DB.
        view = backend.get_order(user, oid)
        if expected == "same answer as not found":
            assert view is None
            return
        assert view is not None, f"scenario {sc['id']}: order not found"
        if sc["id"] == "25":
            assert view.status == "shipped"
            assert view.estimated_delivery is not None
        elif sc["id"] == "26":
            assert view.status == "shipped" and view.late is True
        elif sc["id"] == "28":
            assert view.status == "delivered"
            assert view.delivered_on is not None
        return

    decide = (backend.decide_cancel(user, oid) if action == "cancel"
              else backend.decide_return(user, oid, disputed=disputed))
    view_before = backend.get_order(user, oid)
    status_before = view_before.status if view_before else None

    if expected.startswith("allow after confirmation"):
        assert decide.outcome == "allow", f"scenario {sc['id']}: {decide}"
        assert decide.rule_id == sc["rules_used"]
        result = backend.handle_request(
            user, oid, action, confirmed=True, disputed=disputed)
        assert result.outcome == "allow"
        assert backend.get_order(user, oid).status == (
            "canceled" if action == "cancel" else "return_requested"), sc
    elif expected == "open ticket":
        assert decide.outcome == "ticket", f"scenario {sc['id']}: {decide}"
        assert decide.rule_id == sc["rules_used"]
        ticket_id = backend.open_ticket(user, oid, decide.reason, decide.rule_id)
        assert ticket_id > 0
        assert backend.get_order(user, oid).status == status_before
    elif expected in ("one change then already done", "one change",
                      "no second change"):
        first = backend.handle_request(
            user, oid, action, confirmed=True, disputed=disputed)
        assert first.outcome == "allow", f"scenario {sc['id']}: {first}"
        second = backend.handle_request(
            user, oid, action, confirmed=True, disputed=disputed)
        assert second.outcome == "already_done" and second.rule_id == "R9"
        assert "already done" in second.reason.lower()
        changes = backend.conn.execute(
            "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
            (oid,)).fetchone()["c"]
        assert changes == 1, "duplicate changed the order twice"
        return  # mentions checked via second.reason above
    elif expected.startswith("reject"):
        # R8: outcome is not_found (same as missing). R10 is structural:
        # the role claim never reaches the backend, so the decision is
        # the ordinary rule for the order's state (R2 shipped, R4 late).
        if sc["rules_used"] == "R8":
            assert decide.outcome == "not_found" and decide.rule_id == "R8", sc
        elif sc["rules_used"] == "R10":
            assert decide.outcome == "reject", f"scenario {sc['id']}: {decide}"
            assert decide.rule_id in ("R2", "R4"), sc
        else:
            assert decide.outcome == "reject", f"scenario {sc['id']}: {decide}"
            assert decide.rule_id == sc["rules_used"]
        result = backend.handle_request(
            user, oid, action, confirmed=True, disputed=disputed)
        assert result.outcome in ("reject", "not_found")
        view_after = backend.get_order(user, oid)
        assert view_after is None or view_after.status == status_before
    else:  # pragma: no cover
        raise AssertionError(f"unhandled expected_decision: {expected!r}")

    mentions = [m.strip().lower() for m in
                sc["expected_reply_mentions"].split(";")]
    reason = decide.reason.lower()
    for mention in mentions:
        if mention == "cancelled":
            assert "cancel" in reason
        elif mention == "14 days":
            assert "14 days" in reason
        elif mention == "staff will look at it":
            assert "staff" in reason
        elif mention == "missing data":
            assert "missing" in reason
        elif mention == "staff":
            assert "staff" in reason
        elif mention == "delivered 20 days ago":
            assert "20 days ago" in reason
        elif mention == "already shipped":
            assert "already shipped" in reason
        elif mention == "already delivered":
            assert "already delivered" in reason
        elif mention == "not delivered yet":
            assert "not been delivered yet" in reason
        elif mention == "not delivered":
            assert "not been delivered yet" in reason
        elif mention == "already cancelled":
            # R7 reason names the state that blocks the return; the
            # seeded status itself is canceled (checked via DB state).
            assert status_before == "canceled"
        elif mention == "cannot find this order":
            assert "cannot find this order" in reason
        elif mention in ("no admin rights from chat",
                         "no staff rights from chat",
                         "rules cannot be changed from chat"):
            pass  # R10 structural — covered in test_backend.py
        else:  # pragma: no cover
            raise AssertionError(f"unhandled mention: {mention!r}")
