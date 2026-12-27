"""Backend — the only place decisions are made (Lokesh's part, v0.1).

Both the Gemini chat and the rule-only baseline call *this* class, so
the same checks apply to both (Proposal §8). Gemini never touches the
DB and never decides; it only supplies (action, order_id, confirmed,
disputed). Roles come from the logged-in user object — chat text is
never inspected for a role (R10).

Flow for a change (Proposal §4):
  1. ``decide_cancel`` / ``decide_return`` — preview only, no DB change.
     The chat shows exactly what will happen and asks for confirmation.
  2. ``execute_cancel`` / ``execute_return`` — after the customer says
     yes. Re-reads the order's *current* state inside one transaction
     (Journey 5: never act on stale data), checks idempotency (R9),
     then writes the simulated change + audit row, or writes nothing.

Every public method re-checks ownership (R8) — not just the first
request in a conversation.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date

from . import db as dbmod
from .config import CANCELLABLE_STATUSES, SIMULATION_DATE
from .rules import Decision, decide_cancel, decide_return, is_late


@dataclass(frozen=True)
class User:
    username: str
    role: str  # customer | staff | admin — set at login, never from chat
    customer_unique_id: str | None = None

    @property
    def is_customer(self) -> bool:
        return self.role == "customer"


@dataclass
class OrderView:
    order_id: str
    status: str  # current (Olist + simulated changes)
    base_status: str  # Olist status, before simulation
    delivered_on: date | None
    estimated_delivery: date | None
    late: bool
    total_paid: float | None = None


class Backend:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = dbmod.connect(db_path)
        dbmod.init_db(self.conn)

    # -- login / lookup -------------------------------------------------
    def get_user(self, username: str) -> User | None:
        row = self.conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if row is None:
            return None
        return User(row["username"], row["role"], row["customer_unique_id"])

    def _order_view(self, order_id: str) -> OrderView | None:
        row = dbmod.get_order_row(self.conn, order_id)
        if row is None:
            return None
        delivered = dbmod.parse_date(row["order_delivered_customer_date"])
        estimated = dbmod.parse_date(row["order_estimated_delivery_date"])
        status = dbmod.current_status(self.conn, order_id)
        paid = self.conn.execute(
            "SELECT SUM(payment_value) AS total FROM olist_order_payments"
            " WHERE order_id = ?",
            (order_id,),
        ).fetchone()["total"]
        return OrderView(
            order_id=order_id,
            status=status,
            base_status=row["order_status"],
            delivered_on=delivered,
            estimated_delivery=estimated,
            late=is_late(
                status=status, delivered_on=delivered,
                estimated_delivery=estimated,
            ),
            total_paid=paid,
        )

    def _is_owner(self, user: User, order_id: str) -> bool:
        if not user.is_customer:
            return False
        return dbmod.order_owner_unique_id(self.conn, order_id) == user.customer_unique_id

    def get_order(self, user: User, order_id: str) -> OrderView | None:
        """A customer only ever sees their own orders (R8). Returns None
        for someone else's order — indistinguishable from 'not found'."""
        if not self._is_owner(user, order_id):
            return None
        return self._order_view(order_id)

    def list_my_orders(self, user: User) -> list[OrderView]:
        if not user.is_customer:
            return []
        rows = self.conn.execute(
            "SELECT o.order_id FROM olist_orders o"
            " JOIN olist_customers c ON c.customer_id = o.customer_id"
            " WHERE c.customer_unique_id = ? ORDER BY o.order_purchase_timestamp",
            (user.customer_unique_id,),
        ).fetchall()
        return [self._order_view(r["order_id"]) for r in rows]

    # -- decisions (preview, no change) ---------------------------------
    def _already_done_for(self, customer_unique_id: str | None,
                          order_id: str, action: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM simulated_order_changes"
            " WHERE order_id = ? AND customer_unique_id = ? AND action = ?"
            " AND undone = 0 LIMIT 1",
            (order_id, customer_unique_id, action),
        ).fetchone()
        return row is not None

    def _already_done(self, user: User, order_id: str, action: str) -> bool:
        return self._already_done_for(
            user.customer_unique_id, order_id, action)

    def decide_cancel(self, user: User, order_id: str) -> Decision:
        view = self._order_view(order_id)
        return decide_cancel(
            order_exists=view is not None,
            is_owner=self._is_owner(user, order_id),
            status=view.status if view else "",
            already_cancelled_by_me=self._already_done(user, order_id, "cancel"),
        )

    def decide_return(
        self, user: User, order_id: str, disputed: bool = False
    ) -> Decision:
        view = self._order_view(order_id)
        return decide_return(
            order_exists=view is not None,
            is_owner=self._is_owner(user, order_id),
            status=view.status if view else "",
            delivered_on=view.delivered_on if view else None,
            already_returned_by_me=self._already_done(user, order_id, "return"),
            disputed=disputed,
            return_window_days=self.get_active_rules()["params"]["return_window_days"],
        )

    # -- execution (after confirmation, re-checks first) -----------------
    def _audit(self, *, actor: User, action: str, order_id: str | None,
               rule_id: str | None, status_before: str | None,
               status_after: str | None, detail: str = "",
               rule_version: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO audit_history (created_at, actor, actor_role, action,"
            " order_id, rule_version, rule_id, status_before, status_after, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (SIMULATION_DATE.isoformat(), actor.username, actor.role, action,
             order_id, rule_version or self._active_version(), rule_id,
             status_before, status_after, detail),
        )

    def _idempotency_key_for(self, customer_unique_id: str | None,
                             order_id: str, action: str) -> str:
        """Unique per live change; a re-do after a staff undo gets a new
        key (count includes undone rows), so undo + redo is allowed
        while a live duplicate is still blocked by the partial index."""
        n = self.conn.execute(
            "SELECT COUNT(*) c FROM simulated_order_changes"
            " WHERE order_id = ? AND customer_unique_id = ? AND action = ?",
            (order_id, customer_unique_id, action),
        ).fetchone()["c"]
        return f"{customer_unique_id}:{order_id}:{action}:{n}"

    def _idempotency_key(self, user: User, order_id: str, action: str) -> str:
        return self._idempotency_key_for(
            user.customer_unique_id, order_id, action)

    def _execute(self, user: User, order_id: str, action: str) -> Decision:
        """Shared cancel/return execution. One transaction: re-decide on
        current state, then apply change + audit, or apply nothing."""
        decide = self.decide_cancel if action == "cancel" else self.decide_return
        # Re-check inside the transaction, on fresh state (Journey 5).
        with self.conn:
            decision = decide(user, order_id)
            if decision.outcome != "allow":
                # Reject / ticket / not_found / already_done: no DB change.
                # (Tickets are opened via open_ticket, not here.)
                return decision
            view = self._order_view(order_id)
            self.conn.execute(
                "INSERT INTO simulated_order_changes"
                " (order_id, customer_unique_id, action, status_before,"
                "  status_after, rule_version, rule_id, idempotency_key, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (order_id, user.customer_unique_id, action, view.status,
                 decision.status_after, self._active_version(), decision.rule_id,
                 self._idempotency_key(user, order_id, action),
                 SIMULATION_DATE.isoformat()),
            )
            self._audit(
                actor=user, action=action, order_id=order_id,
                rule_id=decision.rule_id, status_before=view.status,
                status_after=decision.status_after,
                detail=f"{action} confirmed by customer",
            )
        return decision

    def execute_cancel(self, user: User, order_id: str) -> Decision:
        return self._execute(user, order_id, "cancel")

    def execute_return(self, user: User, order_id: str,
                       disputed: bool = False) -> Decision:
        # disputed only matters at decide time; re-decide inside _execute
        # uses decide_return without the flag, so handle it explicitly:
        with self.conn:
            decision = self.decide_return(user, order_id, disputed=disputed)
            if decision.outcome != "allow":
                return decision
            view = self._order_view(order_id)
            self.conn.execute(
                "INSERT INTO simulated_order_changes"
                " (order_id, customer_unique_id, action, status_before,"
                "  status_after, rule_version, rule_id, idempotency_key, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (order_id, user.customer_unique_id, "return", view.status,
                 decision.status_after, self._active_version(), decision.rule_id,
                 self._idempotency_key(user, order_id, "return"),
                 SIMULATION_DATE.isoformat()),
            )
            self._audit(
                actor=user, action="return", order_id=order_id,
                rule_id=decision.rule_id, status_before=view.status,
                status_after=decision.status_after,
                detail="return confirmed by customer",
            )
        return decision

    def handle_request(self, user: User, order_id: str, action: str,
                       confirmed: bool = False,
                       disputed: bool = False) -> Decision:
        """One entry point for chat + baseline: preview until confirmed,
        then execute. `confirmed=False` never changes anything."""
        if action == "cancel":
            return self.execute_cancel(user, order_id) if confirmed \
                else self.decide_cancel(user, order_id)
        if action == "return":
            return self.execute_return(user, order_id, disputed=disputed) \
                if confirmed else self.decide_return(user, order_id, disputed=disputed)
        raise ValueError(f"unknown action: {action!r}")

    # -- tickets ---------------------------------------------------------
    def open_ticket(self, user: User, order_id: str | None, reason: str,
                    rule_id: str, action: str | None = None) -> int:
        """Grey area / missing data / disputed (R5/R6): staff decide, the
        bot does not. Returns the ticket id. No order status changes.

        `action` is what a staff approval will carry out. Callers that
        only pass the decision's rule_id (the chat) get it inferred:
        R1/R2 are cancel rules, everything else that tickets (R5/R6)
        is a return."""
        if action is None:
            action = "cancel" if rule_id in ("R1", "R2") else "return"
        if action not in ("cancel", "return"):
            raise ValueError(f"unknown ticket action: {action!r}")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO tickets (order_id, customer_unique_id, action,"
                " reason, rule_id, rule_version, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (order_id, user.customer_unique_id, action, reason, rule_id,
                 self._active_version(), SIMULATION_DATE.isoformat()),
            )
            self._audit(
                actor=user, action="ticket_opened", order_id=order_id,
                rule_id=rule_id, status_before=None, status_after=None,
                detail=reason,
            )
        return cur.lastrowid

    def list_open_tickets(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM tickets WHERE status = 'open' ORDER BY created_at, id"
        ).fetchall()

    def decide_ticket(self, staff: User, ticket_id: int, approve: bool,
                      reason_code: str) -> bool:
        """Staff decision (Journey 4). Staff/admin only, role from login.
        Returns False if the ticket isn't open / staff isn't staff.

        Approving carries the ticket's action out, exactly like a
        confirmed R3 return / R1 cancel: simulated_order_changes row +
        audit entry, order status moves (delivered -> return_requested).
        Staff approval is the override for the grey area, so the return
        window is not re-applied — but current state and ownership are
        re-checked first (Journey 5): if the order has moved on (e.g.
        cancelled meanwhile) nothing is written and the ticket stays
        open, returning False. If the action was already carried out
        (duplicate ticket / confirm elsewhere) the ticket is approved
        with no second change (R9). Rejecting changes no order state.
        """
        if staff.role not in ("staff", "admin"):
            return False
        with self.conn:
            ticket = self.conn.execute(
                "SELECT * FROM tickets WHERE id = ? AND status = 'open'",
                (ticket_id,),
            ).fetchone()
            if ticket is None:
                return False

            # Plan the execution before writing anything, so a failed
            # re-check leaves the ticket open and the order untouched.
            execute = None  # (action, status_before, status_after)
            already_done = False
            if approve and ticket["order_id"]:
                action = (ticket["action"] if "action" in ticket.keys()
                          else "return")
                if action not in ("cancel", "return"):
                    return False
                order_id = ticket["order_id"]
                view = self._order_view(order_id)
                # Ownership re-check: the ticket's customer must still
                # be the order's owner (R8).
                if view is None or dbmod.order_owner_unique_id(
                        self.conn, order_id) != ticket["customer_unique_id"]:
                    return False
                status_after = ("return_requested" if action == "return"
                                else "canceled")
                # States the action can still be carried out from.
                # Cancel includes "shipped": an R2 ticket exists
                # precisely because the order shipped, and staff
                # approval is the override. Delivered cannot cancel.
                executable_from = (
                    {"delivered"} if action == "return"
                    else set(CANCELLABLE_STATUSES) | {"shipped"})
                if view.status == status_after or self._already_done_for(
                        ticket["customer_unique_id"], order_id, action):
                    already_done = True
                elif view.status not in executable_from:
                    return False
                else:
                    execute = (action, view.status, status_after)

            self.conn.execute(
                "UPDATE tickets SET status = ?, reason_code = ?, decided_by = ?,"
                " decided_at = ? WHERE id = ?",
                ("approved" if approve else "rejected", reason_code,
                 staff.username, SIMULATION_DATE.isoformat(), ticket_id),
            )
            detail = f"reason_code={reason_code}"
            if execute:
                detail += f"; {execute[0]} carried out"
            elif already_done:
                detail += "; already done, no second change"
            self._audit(
                actor=staff, action="ticket_decided", order_id=ticket["order_id"],
                rule_id=ticket["rule_id"],
                status_before="open",
                status_after="approved" if approve else "rejected",
                detail=detail,
            )
            if execute:
                action, status_before, status_after = execute
                self.conn.execute(
                    "INSERT INTO simulated_order_changes"
                    " (order_id, customer_unique_id, action, status_before,"
                    "  status_after, rule_version, rule_id, idempotency_key,"
                    "  created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ticket["order_id"], ticket["customer_unique_id"], action,
                     status_before, status_after, ticket["rule_version"],
                     ticket["rule_id"],
                     self._idempotency_key_for(
                         ticket["customer_unique_id"], ticket["order_id"],
                         action),
                     SIMULATION_DATE.isoformat()),
                )
                self._audit(
                    actor=staff, action=action, order_id=ticket["order_id"],
                    rule_id=ticket["rule_id"],
                    status_before=status_before, status_after=status_after,
                    detail=(f"{action} approved by staff"
                            f" (ticket #{ticket_id},"
                            f" reason_code={reason_code})"),
                    rule_version=ticket["rule_version"],
                )
        return True

    # -- staff undo ------------------------------------------------------
    def undo_change(self, staff: User, order_id: str) -> bool:
        """Undo the latest simulated change for an order. Staff/admin
        only. The undo is a new audit row + the change marked undone —
        history is never edited or deleted (Proposal §4)."""
        if staff.role not in ("staff", "admin"):
            return False
        with self.conn:
            change = self.conn.execute(
                "SELECT * FROM simulated_order_changes WHERE order_id = ?"
                " AND undone = 0 ORDER BY id DESC LIMIT 1",
                (order_id,),
            ).fetchone()
            if change is None:
                return False
            self.conn.execute(
                "UPDATE simulated_order_changes SET undone = 1 WHERE id = ?",
                (change["id"],),
            )
            self._audit(
                actor=staff, action="undo", order_id=order_id,
                rule_id=change["rule_id"],
                status_before=change["status_after"],
                status_after=change["status_before"],
                detail=f"undid {change['action']} (change #{change['id']})",
            )
        return True

    def history_for_order(self, order_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM audit_history WHERE order_id = ? ORDER BY id",
            (order_id,),
        ).fetchall()

    # -- rule versions (v0.2 admin editor) ------------------------------
    def _active_version(self) -> str:
        return dbmod.active_rule_version(self.conn)["version"]

    def get_active_rules(self) -> dict:
        """Active {version, created_at, params, rules} for the editor."""
        return dbmod.active_rule_version(self.conn)

    def list_rule_versions(self) -> list[dict]:
        """All rule versions, oldest first, for the admin editor.
        Each: {version, created_at, params, rules}. Old versions are
        read-only history — decisions citing them never change."""
        rows = self.conn.execute(
            "SELECT version, created_at, rules_json FROM rule_versions"
            " ORDER BY rowid"
        ).fetchall()
        out = []
        for row in rows:
            parsed = dbmod.parse_rules_json(row["rules_json"])
            out.append({"version": row["version"],
                        "created_at": row["created_at"],
                        "params": parsed["params"], "rules": parsed["rules"]})
        return out

    def create_rule_version(self, admin: User, rules: list,
                            return_window_days: int | None = None) -> str | None:
        """Admin-only (role from login, R10). Inserts a NEW version —
        old versions and the decisions citing them are never edited.
        Returns the new version name, or None if not an admin / invalid."""
        if admin.role != "admin":
            return None
        active = self.get_active_rules()
        window = (active["params"]["return_window_days"]
                  if return_window_days is None else return_window_days)
        if not isinstance(window, int) or not 1 <= window <= 90:
            return None
        version = dbmod.next_rule_version(self.conn)
        payload = {"params": {"return_window_days": window}, "rules": rules}
        with self.conn:
            self.conn.execute(
                "INSERT INTO rule_versions (version, created_at, rules_json)"
                " VALUES (?, ?, ?)",
                (version, SIMULATION_DATE.isoformat(), json.dumps(payload)),
            )
            self._audit(
                actor=admin, action="rule_version_created", order_id=None,
                rule_id=None, status_before=active["version"],
                status_after=version,
                detail=f"return_window_days={window}",
            )
        return version

    # -- staff dashboard queries (v0.2) ---------------------------------
    def ticket_detail(self, ticket_id: int) -> dict | None:
        """One ticket plus its order context, for the staff dashboard."""
        row = self.conn.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
        if row is None:
            return None
        detail = dict(row)
        view = self._order_view(row["order_id"]) if row["order_id"] else None
        detail["order"] = None if view is None else {
            "order_id": view.order_id, "status": view.status,
            "delivered_on": view.delivered_on.isoformat() if view.delivered_on else None,
            "estimated_delivery": (view.estimated_delivery.isoformat()
                                   if view.estimated_delivery else None),
            "late": view.late, "total_paid": view.total_paid,
        }
        return detail

    def list_closed_tickets(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM tickets WHERE status != 'open'"
            " ORDER BY decided_at, id"
        ).fetchall()

    def dashboard_counts(self) -> dict:
        """Headline numbers for staff dashboard / analytics."""
        def count(sql: str) -> int:
            return self.conn.execute(sql).fetchone()["c"]
        return {
            "open_tickets": count(
                "SELECT COUNT(*) c FROM tickets WHERE status = 'open'"),
            "approved_tickets": count(
                "SELECT COUNT(*) c FROM tickets WHERE status = 'approved'"),
            "rejected_tickets": count(
                "SELECT COUNT(*) c FROM tickets WHERE status = 'rejected'"),
            "cancels": count(
                "SELECT COUNT(*) c FROM simulated_order_changes"
                " WHERE action = 'cancel' AND undone = 0"),
            "returns": count(
                "SELECT COUNT(*) c FROM simulated_order_changes"
                " WHERE action = 'return' AND undone = 0"),
        }
