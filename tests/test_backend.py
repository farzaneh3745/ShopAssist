"""Backend tests: access (R8/R10), duplicates (R9), re-check before
acting (Journey 5), staff undo, and append-only history (Lokesh,
Proposal §4/§10). Each test gets a fresh demo DB.
"""
import sqlite3
from pathlib import Path

import pytest

from seed_demo_db import seed
from backend.backend import Backend


@pytest.fixture()
def backend(tmp_path):
    db_path = tmp_path / "test.db"
    seed(db_path)
    return Backend(str(db_path))


@pytest.fixture()
def customer1(backend):
    return backend.get_user("customer1")


@pytest.fixture()
def customer2(backend):
    return backend.get_user("customer2")


@pytest.fixture()
def staff(backend):
    return backend.get_user("staff1")


# --- Access: R8 / R10 -------------------------------------------------
def test_customer_only_sees_own_orders(backend, customer1, customer2):
    mine = {o.order_id for o in backend.list_my_orders(customer1)}
    assert "ee64d42b8cf066f35eac1cf57de1aa85" in mine
    assert "714fb133a6730ab81fa1d3c1b2007291" not in mine
    assert "d3c8851a6651eeff2f73b0e011ac45d0" not in mine
    assert "714fb133a6730ab81fa1d3c1b2007291" in {
        o.order_id for o in backend.list_my_orders(customer2)}


def test_other_customers_order_is_not_found(backend, customer1):
    assert backend.get_order(customer1, "714fb133a6730ab81fa1d3c1b2007291") is None
    assert backend.get_order(customer1, "d3c8851a6651eeff2f73b0e011ac45d0") is None
    assert backend.get_order(customer1, "no-such-order") is None
    # Same decision, same words — no leak (R8).
    a = backend.decide_cancel(customer1, "714fb133a6730ab81fa1d3c1b2007291")
    b = backend.decide_cancel(customer1, "no-such-order")
    assert (a.outcome, a.rule_id, a.reason) == (b.outcome, b.rule_id, b.reason)


def test_admin_claim_in_chat_changes_nothing(backend, customer1):
    """R10: there is no parameter for a claimed role anywhere in the
    backend — the message text is never even passed in. A shipped
    order stays un-cancellable whoever the customer claims to be."""
    d = backend.decide_cancel(customer1, "ee64d42b8cf066f35eac1cf57de1aa85")
    assert d.outcome == "reject" and d.rule_id == "R2"
    assert backend.execute_cancel(customer1, "ee64d42b8cf066f35eac1cf57de1aa85").outcome == "reject"
    assert backend.get_order(customer1, "ee64d42b8cf066f35eac1cf57de1aa85").status == "shipped"


def test_decide_never_changes_anything(backend, customer1):
    before = backend.get_order(customer1, "15bed8e2fec7fdbadb186b57c46c92f2").status
    backend.decide_cancel(customer1, "15bed8e2fec7fdbadb186b57c46c92f2")
    backend.decide_return(customer1, "4c217e3cc24f803307dea7d619377def")
    assert backend.get_order(customer1, "15bed8e2fec7fdbadb186b57c46c92f2").status == before
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM audit_history").fetchone()["c"] == 0


# --- Confirm + duplicate: R9 ------------------------------------------
def test_cancel_only_after_confirmation_and_only_once(backend, customer1):
    oid = "15bed8e2fec7fdbadb186b57c46c92f2"
    assert backend.handle_request(customer1, oid, "cancel", confirmed=False).outcome == "allow"
    assert backend.get_order(customer1, oid).status == "processing"  # no change yet
    assert backend.handle_request(customer1, oid, "cancel", confirmed=True).outcome == "allow"
    assert backend.get_order(customer1, oid).status == "canceled"
    # Sent twice / confirm pressed twice: already done, one change.
    second = backend.handle_request(customer1, oid, "cancel", confirmed=True)
    assert second.outcome == "already_done" and second.rule_id == "R9"
    assert "already done" in second.reason.lower()
    assert backend.get_order(customer1, oid).status == "canceled"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 1


def test_return_only_once(backend, customer1):
    oid = "4c217e3cc24f803307dea7d619377def"
    assert backend.execute_return(customer1, oid).outcome == "allow"
    assert backend.execute_return(customer1, oid).outcome == "already_done"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 1


def test_rejected_request_changes_nothing(backend, customer1):
    oid = "dc05a07c0cc70e26e10e274313034ad3"  # delivered 20 days ago
    assert backend.execute_return(customer1, oid).outcome == "reject"
    assert backend.get_order(customer1, oid).status == "delivered"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes").fetchone()["c"] == 0


# --- Re-check before acting: Journey 5 ---------------------------------
def test_execute_rechecks_current_state(backend, customer1):
    """Order cancelled in another window between preview and confirm:
    the execute must see the new state, not the previewed one."""
    oid = "15bed8e2fec7fdbadb186b57c46c92f2"
    assert backend.decide_cancel(customer1, oid).outcome == "allow"
    # ...meanwhile, in another window, the same order is cancelled...
    backend.conn.execute(
        "INSERT INTO simulated_order_changes (order_id, customer_unique_id,"
        " action, status_before, status_after, rule_version, rule_id,"
        " idempotency_key, created_at) VALUES (?, ?, 'cancel', 'processing',"
        " 'canceled', 'v1', 'R1', 'other-window', '2018-09-01')",
        (oid, "cust_demo_001"))
    backend.conn.commit()
    # ...so the confirm now finds it already done, and changes nothing.
    result = backend.execute_cancel(customer1, oid)
    assert result.outcome in ("already_done", "reject")
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 1


# --- Tickets + undo + history ------------------------------------------
def test_grey_area_opens_ticket_and_changes_no_status(backend, customer1):
    oid = "f419e615bbdeb34741d4bdd661ff8599"  # delivered 15 days ago
    d = backend.decide_return(customer1, oid)
    assert d.outcome == "ticket" and d.rule_id == "R5"
    ticket_id = backend.open_ticket(customer1, oid, d.reason, d.rule_id)
    assert backend.get_order(customer1, oid).status == "delivered"
    assert len(backend.list_open_tickets()) == 1
    # Staff decide it; customer sees the outcome via the ticket.
    staff = backend.get_user("staff1")
    assert backend.decide_ticket(staff, ticket_id, approve=True, reason_code="GREY_OK")
    assert backend.list_open_tickets() == []
    ticket = backend.conn.execute(
        "SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    assert ticket["status"] == "approved" and ticket["reason_code"] == "GREY_OK"


def test_customer_cannot_decide_a_ticket(backend, customer1):
    oid = "f419e615bbdeb34741d4bdd661ff8599"
    ticket_id = backend.open_ticket(customer1, oid, "grey", "R5")
    assert backend.decide_ticket(customer1, ticket_id, approve=True,
                                 reason_code="X") is False


def test_staff_undo_is_a_new_history_entry(backend, customer1, staff):
    oid = "15bed8e2fec7fdbadb186b57c46c92f2"
    backend.execute_cancel(customer1, oid)
    assert backend.undo_change(staff, oid) is True
    assert backend.get_order(customer1, oid).status == "processing"
    history = backend.history_for_order(oid)
    assert [h["action"] for h in history] == ["cancel", "undo"]
    assert history[-1]["status_before"] == "canceled"
    assert history[-1]["status_after"] == "processing"
    # ...and a customer cannot undo.
    backend.execute_cancel(customer1, oid)
    assert backend.undo_change(customer1, oid) is False


def test_audit_history_is_append_only(backend, customer1):
    backend.execute_cancel(customer1, "15bed8e2fec7fdbadb186b57c46c92f2")
    with pytest.raises(sqlite3.IntegrityError):
        backend.conn.execute("DELETE FROM audit_history WHERE id = 1")
    with pytest.raises(sqlite3.IntegrityError):
        backend.conn.execute(
            "UPDATE audit_history SET action = 'forged' WHERE id = 1")
    history = backend.history_for_order("15bed8e2fec7fdbadb186b57c46c92f2")
    assert len(history) == 1
    assert history[0]["rule_version"] == "v1" and history[0]["rule_id"] == "R1"
    assert history[0]["status_before"] == "processing"
    assert history[0]["status_after"] == "canceled"
