"""Five full journeys after integration (Lokesh, #21).

Each journey is end to end with fixed inputs and expected results, and
checks the order state before and after. Results are recorded in
evaluation/journeys.md. Simulation date: 2018-09-01.

Journey 1 (29 Dec): accepted return.
Journey 2 (30 Dec): rejected return.
Journey 3 (31 Dec): ticket escalation to staff.
Journeys 4-5 are added one per day; see evaluation/journeys.md.
"""
import pytest

from seed_demo_db import seed
from backend.backend import Backend


@pytest.fixture()
def backend(tmp_path):
    db_path = tmp_path / "journeys.db"
    seed(db_path)
    return Backend(str(db_path))


def test_journey_1_accepted_return(backend):
    """Journey 1: accepted return (R3).

    Input: customer1 asks to return order 4c217e3c... (delivered
    2018-08-27, 5 days before the simulation date), then confirms.
    Expected: preview allows under R3 and changes nothing; after
    confirmation the order is return_requested, with one simulated
    change row and an audit entry.
    """
    oid = "4c217e3cc24f803307dea7d619377def"
    customer = backend.get_user("customer1")
    assert customer is not None and customer.role == "customer"

    # Before state.
    before = backend.get_order(customer, oid)
    assert before is not None and before.status == "delivered"

    # Step 1: request without confirmation — preview only.
    preview = backend.handle_request(customer, oid, "return",
                                     confirmed=False)
    assert preview.outcome == "allow" and preview.rule_id == "R3"
    assert backend.get_order(customer, oid).status == "delivered"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 0

    # Step 2: customer confirms — the return is carried out.
    result = backend.handle_request(customer, oid, "return",
                                    confirmed=True)
    assert result.outcome == "allow" and result.rule_id == "R3"

    # After state.
    after = backend.get_order(customer, oid)
    assert after.status == "return_requested"

    changes = backend.conn.execute(
        "SELECT * FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchall()
    assert len(changes) == 1
    assert changes[0]["status_before"] == "delivered"
    assert changes[0]["status_after"] == "return_requested"
    assert changes[0]["rule_id"] == "R3"

    history = backend.history_for_order(oid)
    assert history, "audit history must record the return"
    assert history[-1]["status_after"] == "return_requested"


def test_journey_2_rejected_return(backend):
    """Journey 2: rejected return (R4).

    Input: customer1 asks to return order dc05a07c... (delivered
    2018-08-12, 20 days before the simulation date), then confirms
    anyway. Expected: both preview and confirmed request reject
    naming R4, the 14-day window and the 20-day age; the order
    stays delivered, with no change row and no ticket.
    """
    oid = "dc05a07c0cc70e26e10e274313034ad3"
    customer = backend.get_user("customer1")
    assert customer is not None and customer.role == "customer"

    # Before state.
    before = backend.get_order(customer, oid)
    assert before is not None and before.status == "delivered"

    # Step 1: request without confirmation — preview rejects.
    preview = backend.handle_request(customer, oid, "return",
                                     confirmed=False)
    assert preview.outcome == "reject" and preview.rule_id == "R4"
    assert "14 days" in preview.reason
    assert "20 days ago" in preview.reason

    # Step 2: customer confirms anyway — still rejected, no change.
    result = backend.handle_request(customer, oid, "return",
                                    confirmed=True)
    assert result.outcome == "reject" and result.rule_id == "R4"
    assert "14 days" in result.reason
    assert "20 days ago" in result.reason

    # After state: unchanged, nothing recorded as carried out.
    after = backend.get_order(customer, oid)
    assert after.status == "delivered"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 0
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM tickets WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 0


def test_journey_3_ticket_escalation_to_staff(backend):
    """Journey 3: ticket escalation to staff (R5).

    Input: customer1 asks to return order f419e615... (delivered
    2018-08-17, 15 days before the simulation date — the R5 grey
    area), confirms, and staff1 then approves the ticket.
    Expected: the request tickets under R5 and changes nothing;
    the ticket is in the staff queue; after staff approval the
    order is return_requested, with one simulated change row and
    audit entries for ticket opened, decided and return.
    """
    oid = "f419e615bbdeb34741d4bdd661ff8599"
    customer = backend.get_user("customer1")
    staff = backend.get_user("staff1")
    assert customer is not None and customer.role == "customer"
    assert staff is not None and staff.role == "staff"

    # Before state.
    before = backend.get_order(customer, oid)
    assert before is not None and before.status == "delivered"

    # Step 1: grey-area request — preview tickets, changes nothing.
    preview = backend.handle_request(customer, oid, "return",
                                     confirmed=False)
    assert preview.outcome == "ticket" and preview.rule_id == "R5"
    assert backend.get_order(customer, oid).status == "delivered"

    # Step 2: customer confirms — still a ticket, no state change;
    # the chat then opens the ticket for staff (as app does).
    result = backend.handle_request(customer, oid, "return",
                                    confirmed=True)
    assert result.outcome == "ticket" and result.rule_id == "R5"
    assert backend.get_order(customer, oid).status == "delivered"
    assert backend.conn.execute(
        "SELECT COUNT(*) c FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchone()["c"] == 0

    ticket_id = backend.open_ticket(customer, oid, result.reason,
                                    result.rule_id)
    open_tickets = backend.list_open_tickets()
    assert [t["id"] for t in open_tickets] == [ticket_id]
    assert open_tickets[0]["action"] == "return"
    assert backend.get_order(customer, oid).status == "delivered"

    # Step 3: staff approves — the return is carried out.
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="GREY_OK") is True
    assert backend.list_open_tickets() == []
    ticket = backend.conn.execute(
        "SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    assert ticket["status"] == "approved"
    assert ticket["decided_by"] == "staff1"

    # After state.
    after = backend.get_order(customer, oid)
    assert after.status == "return_requested"

    changes = backend.conn.execute(
        "SELECT * FROM simulated_order_changes WHERE order_id = ?",
        (oid,)).fetchall()
    assert len(changes) == 1
    assert changes[0]["action"] == "return"
    assert changes[0]["status_before"] == "delivered"
    assert changes[0]["status_after"] == "return_requested"
    assert changes[0]["rule_id"] == "R5"

    history = backend.history_for_order(oid)
    assert [h["action"] for h in history] == [
        "ticket_opened", "ticket_decided", "return"]
    assert history[-1]["actor"] == "staff1"
    assert history[-1]["status_before"] == "delivered"
    assert history[-1]["status_after"] == "return_requested"
