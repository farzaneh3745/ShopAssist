"""Staff dashboard (Sharani's part, v0.2).

Staff and admin see the open tickets, read the case history, approve or
reject with a reason code, preview the customer message and undo a change.

All decisions go through the Backend (Lokesh). The role comes from the
login (backend.get_user), never from anything typed in a chat.

Run:  streamlit run app/staff_dashboard.py
"""
import sys
from datetime import date
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))

from src.backend import Backend
from src.backend import db as dbmod
from src.backend.config import SIMULATION_DATE

DB_PATH = ROOT / "data" / "demo.db"
backend = Backend(str(DB_PATH))

STAFF_USERS = ["staff1", "admin1"]

# label shown to staff -> code saved in the tickets table
APPROVE_CODES = {
    "Item defect confirmed": "ITEM_DEFECT_CONFIRMED",
    "Wrong item delivered": "WRONG_ITEM",
    "Goodwill exception (grey area)": "GOODWILL_EXCEPTION",
    "Missing data checked by staff": "MISSING_DATA_VERIFIED",
}
REJECT_CODES = {
    "Outside policy": "OUTSIDE_POLICY",
    "Not enough evidence": "NOT_ENOUGH_EVIDENCE",
    "Request not valid for this order": "NOT_VALID",
    "Other": "OTHER",
}

st.set_page_config(page_title="ShopAssist staff", layout="wide")


# -- helpers --------------------------------------------------------------
def waiting_days(created_at) -> int:
    """Days a ticket has waited, counted from the simulation date."""
    try:
        return (SIMULATION_DATE - date.fromisoformat(str(created_at)[:10])).days
    except ValueError:
        return 0


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


def preview_message(ticket, approve: bool, code_label: str, note: str) -> str:
    """Text the customer will get (preview only, nothing is sent)."""
    order = ticket["order_id"] or "your request"
    if approve:
        text = (f"Staff reviewed your request for order {order} and approved it. "
                f"Reason: {code_label}.")
    else:
        text = (f"Staff reviewed your request for order {order} and could not "
                f"approve it. Reason: {code_label}.")
    if note.strip():
        text += f" Note from staff: {note.strip()}"
    text += " (Simulated shop: no real order, money or parcel is affected.)"
    return text


def flash(kind: str, text: str):
    st.session_state.flash = (kind, text)


# -- login ----------------------------------------------------------------
def show_login():
    st.title("ShopAssist: staff login")
    username = st.selectbox("Who are you?", STAFF_USERS)
    if st.button("Log in"):
        st.session_state.staff_username = username
        st.rerun()


username = st.session_state.get("staff_username")
if not username:
    show_login()
    st.stop()

staff = backend.get_user(username)
if staff is None or staff.role not in ("staff", "admin"):
    st.error("This page is only for staff and admin accounts.")
    st.session_state.pop("staff_username", None)
    st.stop()

with st.sidebar:
    st.write(f"Logged in as **{staff.username}** ({staff.role})")
    if st.button("Log out"):
        st.session_state.pop("staff_username", None)
        st.rerun()

st.title("Staff dashboard")

if "flash" in st.session_state:
    kind, text = st.session_state.pop("flash")
    (st.success if kind == "success" else st.error)(text)

# -- queue ----------------------------------------------------------------
tickets = rows_to_dicts(backend.list_open_tickets())
for t in tickets:
    t["waiting_days"] = waiting_days(t["created_at"])
tickets.sort(key=lambda t: (-t["waiting_days"], t["id"]))  # longest wait first

st.metric("Open tickets", len(tickets))

if not tickets:
    st.info("No open tickets. Tickets appear here when a customer's request "
            "is a grey area (R5) or has missing data (R6).")
else:
    st.subheader("Queue (longest waiting first)")
    st.dataframe(
        [
            {
                "Ticket": t["id"],
                "Order": t["order_id"],
                "Rule": t["rule_id"],
                "Waiting (days)": t["waiting_days"],
                "Reason": t["reason"],
            }
            for t in tickets
        ],
        use_container_width=True,
        hide_index=True,
    )

    # -- case view --------------------------------------------------------
    st.subheader("Case")
    by_id = {t["id"]: t for t in tickets}
    ticket_id = st.selectbox(
        "Open a ticket",
        list(by_id),
        format_func=lambda i: f"#{i}: {by_id[i]['reason'][:60]}",
    )
    ticket = by_id[ticket_id]
    order_id = ticket["order_id"]

    left, right = st.columns(2)
    with left:
        st.markdown(f"**Ticket #{ticket['id']}**")
        st.write(f"Order: `{order_id}`" if order_id else "Order: none given")
        st.write(f"Rule: {ticket['rule_id']} (version {ticket['rule_version']})")
        st.write(f"Opened: {ticket['created_at']} "
                 f"({ticket['waiting_days']} days waiting)")
        st.write(f"Reason: {ticket['reason']}")
        if order_id:
            try:
                st.write(f"Current order status: "
                         f"**{dbmod.current_status(backend.conn, order_id)}**")
            except Exception:
                st.write("Current order status: not available")
    with right:
        st.markdown("**History of this order**")
        if order_id:
            history = rows_to_dicts(backend.history_for_order(order_id))
            if history:
                st.dataframe(
                    [
                        {
                            "When": h["created_at"],
                            "Who": f"{h['actor']} ({h['actor_role']})",
                            "Action": h["action"],
                            "Rule": h["rule_id"],
                            "Before": h["status_before"],
                            "After": h["status_after"],
                            "Detail": h["detail"],
                        }
                        for h in history
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.write("No history yet.")
        else:
            st.write("This ticket has no order, so there is no order history.")

    # -- decision ---------------------------------------------------------
    st.subheader("Decision")
    decision = st.radio("Your decision", ["Approve", "Reject"], horizontal=True,
                        key=f"decision_{ticket_id}")
    approve = decision == "Approve"
    codes = APPROVE_CODES if approve else REJECT_CODES
    code_label = st.selectbox("Reason code", list(codes),
                              key=f"code_{ticket_id}_{decision}")
    note = st.text_area("Short note for the customer (optional)",
                        key=f"note_{ticket_id}")

    st.markdown("**Preview of the message the customer will get**")
    st.info(preview_message(ticket, approve, code_label, note))

    if st.button("Save decision", type="primary"):
        ok = backend.decide_ticket(staff, ticket_id, approve, codes[code_label])
        if ok:
            flash("success", f"Ticket #{ticket_id} "
                             f"{'approved' if approve else 'rejected'} "
                             f"({codes[code_label]}).")
        else:
            flash("error", "The decision was not saved. The ticket may already "
                           "be decided, or your role is not allowed.")
        st.rerun()

    # -- undo -------------------------------------------------------------
    if order_id:
        st.subheader("Undo")
        st.caption("Undo the latest simulated change for this order "
                   "(for example a cancellation that was a mistake). "
                   "The undo is added to the history; nothing is deleted.")
        if st.button("Undo latest change for this order"):
            if backend.undo_change(staff, order_id):
                flash("success", f"Latest change for order {order_id} was undone.")
            else:
                flash("error", "Nothing to undo for this order.")
            st.rerun()

# -- decided tickets ------------------------------------------------------
with st.expander("Already decided tickets"):
    decided = rows_to_dicts(
        backend.conn.execute(
            "SELECT id, order_id, rule_id, status, reason_code, decided_by,"
            " decided_at FROM tickets WHERE status != 'open' ORDER BY id DESC"
        ).fetchall()
    )
    if decided:
        st.dataframe(decided, use_container_width=True, hide_index=True)
    else:
        st.write("None yet.")
