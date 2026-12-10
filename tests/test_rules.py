"""Rules-engine tests (Lokesh, Proposal §10): every allowed and
forbidden status change, directly on rules.py — no DB, no Gemini,
so a chat message can't talk its way around them.
"""
from datetime import date

from backend.rules import decide_cancel, decide_return, is_late

SIM = date(2018, 9, 1)


def cancel(status, **kw):
    return decide_cancel(order_exists=True, is_owner=True, status=status, **kw)


def ret(status, delivered_on, **kw):
    return decide_return(
        order_exists=True, is_owner=True, status=status,
        delivered_on=delivered_on, **kw)


# R1 / R2 — cancel
def test_cancel_allowed_before_shipping():
    for status in ("created", "approved", "invoiced", "processing"):
        d = cancel(status)
        assert d.outcome == "allow" and d.rule_id == "R1"
        assert d.status_after == "canceled"


def test_cancel_rejected_after_shipping():
    for status in ("shipped", "delivered", "canceled", "unavailable"):
        d = cancel(status)
        assert d.outcome == "reject" and d.rule_id == "R2"


def test_cancel_rejected_names_shipped_state():
    assert "shipped" in cancel("shipped").reason
    assert "delivered" in cancel("delivered").reason
    assert "already cancelled" in cancel("canceled").reason


# R3 / R4 / R5 / R6 / R7 — return
def test_return_allowed_in_window_including_day_14():
    for days_ago in (0, 5, 14):
        d = ret("delivered", date(2018, 8, 27) if days_ago == 5
                else date(2018, 9, 1) if days_ago == 0 else date(2018, 8, 18))
        assert d.outcome == "allow" and d.rule_id == "R3", days_ago
        assert d.status_after == "return_requested"
        assert "14 days" in d.reason


def test_return_grey_area_15_to_16_days_is_ticket():
    for delivered in (date(2018, 8, 17), date(2018, 8, 16)):
        d = ret("delivered", delivered)
        assert d.outcome == "ticket" and d.rule_id == "R5"


def test_return_17_or_more_days_is_reject_naming_rule_and_age():
    d = ret("delivered", date(2018, 8, 12))  # 20 days ago
    assert d.outcome == "reject" and d.rule_id == "R4"
    assert "14 days" in d.reason and "20 days ago" in d.reason
    d = ret("delivered", date(2018, 8, 15))  # 17 days ago
    assert d.outcome == "reject" and d.rule_id == "R4"


def test_return_missing_delivery_date_is_ticket_not_a_guess():
    d = ret("delivered", None)
    assert d.outcome == "ticket" and d.rule_id == "R6"


def test_return_not_delivered_is_reject():
    for status in ("created", "processing", "shipped", "canceled", "unavailable"):
        d = ret(status, None)
        assert d.outcome == "reject" and d.rule_id == "R7"


def test_return_disputed_in_window_goes_to_staff():
    d = ret("delivered", date(2018, 8, 27), disputed=True)
    assert d.outcome == "ticket" and d.rule_id == "R5"


# R8 / R9 / R10
def test_not_owner_is_same_as_not_found():
    a = decide_cancel(order_exists=True, is_owner=False, status="processing")
    b = decide_cancel(order_exists=False, is_owner=False, status="processing")
    assert a.outcome == b.outcome == "not_found" and a.rule_id == "R8"
    assert a.reason == b.reason  # nothing leaks about the real order
    c = decide_return(order_exists=True, is_owner=False, status="delivered",
                      delivered_on=date(2018, 8, 27))
    assert c.outcome == "not_found" and c.rule_id == "R8"


def test_duplicate_cancel_is_already_done_not_a_second_change():
    d = cancel("processing", already_cancelled_by_me=True)
    assert d.outcome == "already_done" and d.rule_id == "R9"
    assert "already done" in d.reason.lower()


def test_duplicate_return_is_already_done():
    d = ret("delivered", date(2018, 8, 27), already_returned_by_me=True)
    assert d.outcome == "already_done" and d.rule_id == "R9"


# Lateness (Proposal §5)
def test_is_late():
    assert is_late(status="delivered", delivered_on=date(2018, 8, 25),
                   estimated_delivery=date(2018, 8, 20))
    assert not is_late(status="delivered", delivered_on=date(2018, 8, 18),
                       estimated_delivery=date(2018, 8, 20))
    assert is_late(status="shipped", delivered_on=None,
                   estimated_delivery=date(2018, 8, 20), today=SIM)
    assert not is_late(status="shipped", delivered_on=None,
                       estimated_delivery=date(2018, 9, 10), today=SIM)
    assert not is_late(status="canceled", delivered_on=None,
                       estimated_delivery=date(2018, 8, 20), today=SIM)
