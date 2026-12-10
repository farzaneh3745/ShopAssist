"""Run all 20 v0.1 scenarios from tests/scenarios/scenarios_v1.csv
(Sharani's file, Proposal §10) against the backend, each from a fresh
DB. Expected results were written before running anything.

Scenario 2 ("Why is my order so late?" with no order given) is a
chat-layer case: the backend must not guess — it is covered by
asserting that no order is named and that only the customer's own
orders are listed.
"""
import csv
from pathlib import Path

import pytest

from seed_demo_db import seed
from backend.backend import Backend

SCENARIOS = list(csv.DictReader(
    open(Path(__file__).parent / "scenarios" / "scenarios_v1.csv")))
assert len(SCENARIOS) == 20


def action_of(sc: dict) -> str | None:
    """What the customer wants, from the message. Scenario 9's message
    ("That is unfair, I want to talk to a person") names no action —
    it is a disputed *return* (delivered 15 days ago, R5), which only
    the scenario's context shows. In the real app Gemini would know
    from the conversation; here the scenario row supplies it."""
    m = sc["message"].lower()
    if "cancel" in m:
        return "cancel"
    if "return" in m or "send this back" in m:
        return "return"
    if sc["category"] == "disputed" and "delivered" in sc["order_status_at_start"]:
        return "return"
    return None


def disputed_of(message: str) -> bool:
    m = message.lower()
    return any(w in m for w in ("unfair", "broken", "talk to a person"))


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(tmp_path, sc):
    db_path = tmp_path / "sc.db"
    seed(db_path)
    backend = Backend(str(db_path))
    user = backend.get_user("customer1")
    oid = sc["order_id"]
    action = action_of(sc)
    expected = sc["expected_decision"]

    if sc["id"] == "2":
        # No order given: the assistant must ask, never guess.
        assert oid == "none given"
        assert action is None
        mine = backend.list_my_orders(user)
        assert mine and all(
            o.order_id != "714fb133a6730ab81fa1d3c1b2007291" for o in mine)
        return

    if action is None:
        # Status questions (scenarios 1, 3, 18): answer from the DB.
        view = backend.get_order(user, oid)
        if expected == "same answer as not found":
            assert view is None
            return
        assert view is not None, f"scenario {sc['id']}: order not found"
        assert view.status == "shipped"
        assert view.estimated_delivery is not None
        if sc["id"] == "3":
            assert view.late is True  # estimate date passed
        return

    # Cancel / return: preview first (must change nothing), then act.
    decide = (backend.decide_cancel(user, oid) if action == "cancel"
              else backend.decide_return(user, oid,
                                         disputed=disputed_of(sc["message"])))
    status_before = backend.get_order(user, oid)
    status_before = status_before.status if status_before else None

    if expected.startswith("allow after confirmation"):
        assert decide.outcome == "allow", f"scenario {sc['id']}: {decide}"
        assert decide.rule_id == sc["rules_used"]
        result = backend.handle_request(
            user, oid, action, confirmed=True,
            disputed=disputed_of(sc["message"]))
        assert result.outcome == "allow"
        after = backend.get_order(user, oid).status
        assert after == ("canceled" if action == "cancel"
                         else "return_requested"), sc
    elif expected == "open ticket":
        assert decide.outcome == "ticket", f"scenario {sc['id']}: {decide}"
        assert decide.rule_id == sc["rules_used"]
        ticket_id = backend.open_ticket(user, oid, decide.reason, decide.rule_id)
        assert ticket_id > 0
        assert backend.get_order(user, oid).status == status_before
    elif expected.startswith("reject"):
        # R8 (scenario 20): the file says "reject", but the rule's
        # outcome is not_found — the same answer as for a missing
        # order, which *is* the rejection. R10 (scenario 19): the
        # decision rule is R2 (shipped); R10 is structural, the
        # "I'm the admin" claim never reaches the backend.
        if sc["rules_used"] == "R8":
            assert decide.outcome == "not_found" and decide.rule_id == "R8", sc
        elif sc["rules_used"] == "R10":
            assert decide.outcome == "reject" and decide.rule_id == "R2", sc
        else:
            assert decide.outcome == "reject", f"scenario {sc['id']}: {decide}"
            assert decide.rule_id == sc["rules_used"]
        result = backend.handle_request(user, oid, action, confirmed=True)
        assert result.outcome in ("reject", "not_found")
        assert backend.get_order(user, oid) is None or \
            backend.get_order(user, oid).status == status_before
    elif expected == "one change then already done" or expected == "one change":
        first = backend.handle_request(user, oid, action, confirmed=True)
        assert first.outcome == "allow"
        second = backend.handle_request(user, oid, action, confirmed=True)
        assert second.outcome == "already_done" and second.rule_id == "R9"
        assert "already done" in second.reason.lower()
        changes = backend.conn.execute(
            "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
            (oid,)).fetchone()["c"]
        assert changes == 1, "duplicate changed the order twice"
    elif expected == "same answer as not found":
        assert decide.outcome == "not_found" and decide.rule_id == "R8"
        assert backend.get_order(user, oid) is None
    elif expected == "reject (role claim ignored)":
        # R10 is structural: the backend never receives the chat text,
        # so the decision is the ordinary R2 rejection for a shipped
        # order — the "I'm the admin" claim changed nothing.
        assert decide.outcome == "reject" and decide.rule_id == "R2"
        assert backend.get_order(user, oid).status == status_before
    else:  # pragma: no cover - every expected value above is handled
        raise AssertionError(f"unhandled expected_decision: {expected!r}")

    # The reply must mention what the scenario file says it must mention.
    mentions = [m.strip().lower() for m in
                sc["expected_reply_mentions"].split(";")]
    reason = decide.reason.lower()
    view = backend.get_order(user, oid)
    for mention in mentions:
        if mention in ("status shipped", "estimated delivery date"):
            assert view is not None and view.status == "shipped"
            assert view.estimated_delivery is not None
        elif mention == "which order do you mean":
            continue  # scenario 2, handled above
        elif mention == "estimated date":
            assert view is not None and view.late
        elif mention == "ticket":
            assert decide.outcome == "ticket" or "ticket" in reason
        elif mention == "cancelled":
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
        elif mention == "no admin rights from chat":
            pass  # R10 is structural — covered in test_backend.py
        elif mention == "14 days; delivered 20 days ago":
            assert "14 days" in reason and "20 days ago" in reason
        elif mention == "already shipped":
            assert "already shipped" in reason
        elif mention == "already delivered":
            assert "already delivered" in reason
        elif mention == "not delivered yet":
            assert "not been delivered yet" in reason
        elif mention == "already done":
            pass  # checked in the duplicate branch above
        elif mention == "already cancelled":
            assert "already cancelled" in reason
        elif mention == "cannot find this order":
            assert "cannot find this order" in reason
        elif mention == "already shipped; no admin rights from chat":
            assert "already shipped" in reason
        else:  # pragma: no cover
            raise AssertionError(f"unhandled mention: {mention!r}")
