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
    # Ticket stays open, order untouched (R10: role from login only).
    assert len(backend.list_open_tickets()) == 1
    assert backend.get_order(customer1, oid).status == "delivered"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes").fetchone()["c"] == 0


# --- Ticket approval carries the action out (staff-page journey) ------
def test_approved_return_ticket_carries_out_the_return(backend, customer1, staff):
    """Reported gap: R5 ticket approved on the staff page, but the
    order stayed 'delivered'. Approval must do the return, like a
    confirmed R3 return: status, change row and audit entries."""
    oid = "f419e615bbdeb34741d4bdd661ff8599"  # delivered 15 days ago
    d = backend.decide_return(customer1, oid)
    assert d.outcome == "ticket" and d.rule_id == "R5"
    ticket_id = backend.open_ticket(customer1, oid, d.reason, d.rule_id)
    assert backend.get_order(customer1, oid).status == "delivered"

    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="GREY_OK") is True

    assert backend.get_order(customer1, oid).status == "return_requested"
    ticket = backend.conn.execute(
        "SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    assert ticket["status"] == "approved" and ticket["decided_by"] == "staff1"
    changes = backend.conn.execute(
        "SELECT * FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchall()
    assert len(changes) == 1
    assert changes[0]["action"] == "return"
    assert changes[0]["status_before"] == "delivered"
    assert changes[0]["status_after"] == "return_requested"
    assert changes[0]["customer_unique_id"] == "cust_demo_001"
    assert changes[0]["rule_id"] == "R5"
    assert changes[0]["rule_version"] == "v1"
    history = backend.history_for_order(oid)
    assert [h["action"] for h in history] == [
        "ticket_opened", "ticket_decided", "return"]
    assert history[-1]["actor"] == "staff1"
    assert history[-1]["status_before"] == "delivered"
    assert history[-1]["status_after"] == "return_requested"
    assert f"ticket #{ticket_id}" in history[-1]["detail"]


def test_rejected_return_ticket_changes_nothing(backend, customer1, staff):
    oid = "f419e615bbdeb34741d4bdd661ff8599"
    ticket_id = backend.open_ticket(customer1, oid, "grey", "R5")
    assert backend.decide_ticket(staff, ticket_id, approve=False,
                                 reason_code="TOO_LATE") is True
    assert backend.get_order(customer1, oid).status == "delivered"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes").fetchone()["c"] == 0
    ticket = backend.conn.execute(
        "SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    assert ticket["status"] == "rejected"
    assert [h["action"] for h in backend.history_for_order(oid)] == [
        "ticket_opened", "ticket_decided"]


def test_approving_a_ticket_twice_does_not_double_apply(backend, customer1, staff):
    oid = "f419e615bbdeb34741d4bdd661ff8599"
    ticket_id = backend.open_ticket(customer1, oid, "grey", "R5")
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="GREY_OK") is True
    # Same ticket again: no longer open, nothing more happens.
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="GREY_OK") is False
    # A second ticket for the same return: approved, but already done
    # (R9) — still exactly one change.
    ticket2 = backend.open_ticket(customer1, oid, "grey again", "R5")
    assert backend.decide_ticket(staff, ticket2, approve=True,
                                 reason_code="GREY_OK") is True
    assert backend.get_order(customer1, oid).status == "return_requested"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 1


def test_approved_r6_ticket_carries_out_the_return(backend, customer1, staff):
    oid = "2d1e2d5bf4dc7227b3bfebb81328c15f"  # delivered, no delivery date
    d = backend.decide_return(customer1, oid)
    assert d.outcome == "ticket" and d.rule_id == "R6"
    ticket_id = backend.open_ticket(customer1, oid, d.reason, d.rule_id)
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="DATE_OK") is True
    assert backend.get_order(customer1, oid).status == "return_requested"


def test_approved_cancel_ticket_carries_out_the_cancel(backend, customer1, staff):
    """Generic action: an R2 ticket for a shipped order, approved by
    staff, cancels it (staff override), with change + audit rows."""
    oid = "ee64d42b8cf066f35eac1cf57de1aa85"  # shipped
    assert backend.decide_cancel(customer1, oid).rule_id == "R2"
    ticket_id = backend.open_ticket(customer1, oid, "please cancel anyway", "R2")
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="GOODWILL") is True
    assert backend.get_order(customer1, oid).status == "canceled"
    changes = backend.conn.execute(
        "SELECT * FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchall()
    assert len(changes) == 1 and changes[0]["action"] == "cancel"
    assert changes[0]["status_before"] == "shipped"
    assert changes[0]["status_after"] == "canceled"


def test_approve_ticket_rechecks_current_state(backend, customer1, staff):
    """Order cancelled in another window after the ticket opened:
    approving the return must not act on stale state — it fails,
    the ticket stays open, and no return change is written."""
    oid = "f419e615bbdeb34741d4bdd661ff8599"
    ticket_id = backend.open_ticket(customer1, oid, "grey", "R5")
    backend.conn.execute(
        "INSERT INTO simulated_order_changes (order_id, customer_unique_id,"
        " action, status_before, status_after, rule_version, rule_id,"
        " idempotency_key, created_at) VALUES (?, ?, 'cancel', 'delivered',"
        " 'canceled', 'v1', 'R2', 'other-window', '2018-09-01')",
        (oid, "cust_demo_001"))
    backend.conn.commit()
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="GREY_OK") is False
    assert len(backend.list_open_tickets()) == 1
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes"
        " WHERE order_id = ? AND action = 'return'",
        (oid,)).fetchone()["c"] == 0


def test_tickets_table_gains_action_column_on_old_db(tmp_path):
    """A DB created before tickets.action existed is migrated by
    init_db; old rows default to 'return' (R5/R6 were the only
    ticket outcomes then)."""
    from backend import db as dbmod
    db_path = tmp_path / "old.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "CREATE TABLE tickets (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " order_id TEXT, customer_unique_id TEXT NOT NULL,"
        " reason TEXT NOT NULL, rule_id TEXT NOT NULL,"
        " rule_version TEXT NOT NULL,"
        " status TEXT NOT NULL DEFAULT 'open'"
        " CHECK (status IN ('open', 'approved', 'rejected')),"
        " reason_code TEXT, decided_by TEXT, created_at TEXT NOT NULL,"
        " decided_at TEXT)")
    conn.execute(
        "INSERT INTO tickets (order_id, customer_unique_id, reason, rule_id,"
        " rule_version, created_at) VALUES ('o1', 'cust_demo_001', 'grey',"
        " 'R5', 'v1', '2018-09-01')")
    conn.commit()
    dbmod.init_db(conn)
    row = conn.execute("SELECT action FROM tickets WHERE id = 1").fetchone()
    assert row["action"] == "return"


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
