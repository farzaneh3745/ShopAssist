"""Rule-version API + staff dashboard queries (v0.2, Lokesh).

Covers the admin editor contract Sharani builds against: only an
admin (role from login, R10) can create a version, a new return
window actually changes decisions, and changes made under v1 still
cite v1 after v2 exists.
"""
import pytest

from seed_demo_db import seed
from backend.backend import Backend

LATE_ORDER = "dc05a07c0cc70e26e10e274313034ad3"   # delivered 20 days ago
OK_ORDER = "4c217e3cc24f803307dea7d619377def"     # delivered 5 days ago
CANCEL_ORDER = "15bed8e2fec7fdbadb186b57c46c92f2"  # processing


@pytest.fixture()
def backend(tmp_path):
    db_path = tmp_path / "test.db"
    seed(db_path)
    return Backend(str(db_path))


@pytest.fixture()
def customer1(backend):
    return backend.get_user("customer1")


@pytest.fixture()
def staff(backend):
    return backend.get_user("staff1")


@pytest.fixture()
def admin(backend):
    return backend.get_user("admin1")


def test_active_rules_start_at_v1_with_14_day_window(backend):
    active = backend.get_active_rules()
    assert active["version"] == "v1"
    assert active["params"]["return_window_days"] == 14
    assert [r["id"] for r in active["rules"]] == [f"R{i}" for i in range(1, 11)]


def test_only_admin_can_create_a_version(backend, customer1, staff):
    assert backend.create_rule_version(customer1, [], return_window_days=30) is None
    assert backend.create_rule_version(staff, [], return_window_days=30) is None
    assert backend.get_active_rules()["version"] == "v1"


def test_invalid_window_is_rejected(backend, admin):
    assert backend.create_rule_version(admin, [], return_window_days=0) is None
    assert backend.create_rule_version(admin, [], return_window_days=999) is None
    assert backend.get_active_rules()["version"] == "v1"


def test_new_window_changes_return_decision(backend, customer1, admin):
    # 20 days ago: too late under v1's 14-day window (R4) ...
    d = backend.decide_return(customer1, LATE_ORDER)
    assert (d.outcome, d.rule_id) == ("reject", "R4")
    # ... allowed once an admin widens the window to 30 days in v2.
    rules = backend.get_active_rules()["rules"]
    assert backend.create_rule_version(admin, rules, return_window_days=30) == "v2"
    d = backend.decide_return(customer1, LATE_ORDER)
    assert (d.outcome, d.rule_id) == ("allow", "R3")
    assert "30 days" in d.reason


def test_old_changes_still_cite_v1_after_v2(backend, customer1, admin):
    assert backend.execute_cancel(customer1, CANCEL_ORDER).outcome == "allow"
    backend.create_rule_version(admin, [], return_window_days=30)
    assert backend.execute_return(customer1, OK_ORDER).outcome == "allow"
    rows = backend.conn.execute(
        "SELECT action, rule_version FROM simulated_order_changes ORDER BY id"
    ).fetchall()
    assert [(r["action"], r["rule_version"]) for r in rows] == [
        ("cancel", "v1"), ("return", "v2")]


def test_dashboard_queries(backend, customer1, staff):
    ticket_id = backend.open_ticket(customer1, OK_ORDER, "grey area", "R5")
    detail = backend.ticket_detail(ticket_id)
    assert detail["status"] == "open"
    assert detail["order"]["order_id"] == OK_ORDER
    assert detail["order"]["status"] == "delivered"
    assert backend.ticket_detail(99999) is None

    assert backend.dashboard_counts() == {
        "open_tickets": 1, "approved_tickets": 0, "rejected_tickets": 0,
        "cancels": 0, "returns": 0}
    assert backend.decide_ticket(staff, ticket_id, approve=True,
                                 reason_code="goodwill")
    assert [t["id"] for t in backend.list_closed_tickets()] == [ticket_id]
    assert backend.list_open_tickets() == []
    backend.execute_cancel(customer1, CANCEL_ORDER)
    counts = backend.dashboard_counts()
    assert counts["approved_tickets"] == 1 and counts["cancels"] == 1


def test_list_rule_versions_oldest_first(backend, admin):
    assert [v["version"] for v in backend.list_rule_versions()] == ["v1"]
    backend.create_rule_version(admin, [], return_window_days=21)
    versions = backend.list_rule_versions()
    assert [v["version"] for v in versions] == ["v1", "v2"]
    assert versions[0]["params"]["return_window_days"] == 14
    assert versions[1]["params"]["return_window_days"] == 21
