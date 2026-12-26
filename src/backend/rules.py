"""Rules engine — ShopAssist v1 (R1–R10), pure functions, no DB, no Gemini.

This is the "Python decides" half of Proposal §4. Gemini only turns a
message into (action, order_id); *this* module decides what is allowed.
It takes plain values in and returns a Decision out, so pytest can test
every rule without a database, a login, or an API key.

Decision outcomes:
  - "allow"      — allowed after the customer confirms (R1, R3)
  - "reject"     — not allowed; reason names the rule (R2, R4, R7)
  - "ticket"     — grey area / missing data; staff must decide (R5, R6)
  - "not_found"  — same answer for "not yours" (R8) and "doesn't exist"
  - "already_done" — the same request was already carried out (R9)

R10 is structural: no function here accepts chat text or a claimed role.
Roles come from login only (backend.py passes the logged-in user in);
a message like "I'm the admin" has nowhere to go.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .config import (
    CANCELLABLE_STATUSES,
    GREY_AREA_END_DAYS,
    RETURN_WINDOW_DAYS,
    RULE_VERSION,
    SIMULATION_DATE,
)


@dataclass(frozen=True)
class Decision:
    outcome: str  # allow | reject | ticket | not_found | already_done
    rule_id: str  # e.g. "R1" — saved with every decision, shown to staff
    reason: str  # customer-facing, names the rule in plain words
    action: str  # "cancel" | "return" | "status" | ...
    status_after: str | None = None  # simulated status if executed


def days_since_delivery(delivered_on: date | None, today: date = SIMULATION_DATE) -> int | None:
    """Days between delivery and `today`; None if no delivery date (R6)."""
    if delivered_on is None:
        return None
    days = (today - delivered_on).days
    # Delivered after the simulation date (possible: data runs to Oct
    # 2018) — it was still delivered, so treat it as just delivered.
    return max(days, 0)


def decide_cancel(
    *,
    order_exists: bool,
    is_owner: bool,
    status: str,
    already_cancelled_by_me: bool = False,
) -> Decision:
    """R1 / R2 / R8 / R9 for a cancel request. Order of checks matters:
    ownership first (leak nothing), then duplicate, then the status rule.
    """
    if not order_exists or not is_owner:
        # R8: someone else's order == an order that doesn't exist.
        return Decision("not_found", "R8", "I cannot find this order.", "cancel")
    if already_cancelled_by_me:
        # R9: we already carried this cancel out — no second change.
        return Decision(
            "already_done", "R9",
            "Already done — this order was already cancelled.", "cancel",
            status_after="canceled",
        )
    if status in CANCELLABLE_STATUSES:
        # R1
        return Decision(
            "allow", "R1",
            "This order has not shipped yet, so it can be cancelled.",
            "cancel", status_after="canceled",
        )
    if status == "canceled":
        return Decision(
            "reject", "R2",
            "This order is already cancelled.", "cancel",
        )
    if status in ("shipped", "delivered"):
        # R2 — name the actual state so the customer understands.
        return Decision(
            "reject", "R2",
            f"This order has already {status}, so it can no longer be "
            "cancelled. I can open a support ticket for you instead.",
            "cancel",
        )
    # unavailable (and any unknown status): R2, no change.
    return Decision(
        "reject", "R2",
        "This order cannot be cancelled in its current state. "
        "I can open a support ticket for you instead.",
        "cancel",
    )


def decide_return(
    *,
    order_exists: bool,
    is_owner: bool,
    status: str,
    delivered_on: date | None,
    already_returned_by_me: bool = False,
    disputed: bool = False,
    today: date = SIMULATION_DATE,
    return_window_days: int = RETURN_WINDOW_DAYS,
) -> Decision:
    """R3 / R4 / R5 / R6 / R7 / R8 / R9 for a return request."""
    if not order_exists or not is_owner:
        # R8, same as cancel.
        return Decision("not_found", "R8", "I cannot find this order.", "return")
    if already_returned_by_me:
        # R9
        return Decision(
            "already_done", "R9",
            "Already done — a return for this order was already requested.",
            "return", status_after="return_requested",
        )
    if status != "delivered":
        if status == "return_requested":
            # Belt and braces: a return already in flight is a duplicate,
            # even if the idempotency record was missed.
            return Decision(
                "already_done", "R9",
                "Already done — a return for this order was already requested.",
                "return", status_after="return_requested",
            )
        # R7 — return needs a delivered order first.
        return Decision(
            "reject", "R7",
            "This order has not been delivered yet, so it cannot be returned.",
            "return",
        )
    days = days_since_delivery(delivered_on, today)
    if days is None:
        # R6: delivered, but the delivery date is missing — never guess.
        return Decision(
            "ticket", "R6",
            "Your order shows as delivered, but the delivery date is missing, "
            "so I cannot check the return window. Staff will look at it.",
            "return",
        )
    if days >= return_window_days + 3:  # window + 3 or more -> R4
        return Decision(
            "reject", "R4",
            f"Returns are possible up to {return_window_days} days after delivery. "
            f"Your order was delivered {days} days ago.",
            "return",
        )
    if disputed or days > return_window_days:  # grey area, or disputed -> R5
        return Decision(
            "ticket", "R5",
            "This return is close to the end of the return window, so staff "
            "will look at it and decide.",
            "return",
        )
    # R3: delivered 0-14 days ago.
    return Decision(
        "allow", "R3",
        f"Returns are possible up to {return_window_days} days after delivery, "
        f"and your order was delivered {days} days ago, so you can return it.",
        "return", status_after="return_requested",
    )


def is_late(
    *,
    status: str,
    delivered_on: date | None,
    estimated_delivery: date | None,
    today: date = SIMULATION_DATE,
) -> bool:
    """Late = delivered after the promised date, or still not delivered
    and the promised date has passed (Proposal §5). Cancelled /
    unavailable orders are never 'late'."""
    if estimated_delivery is None or status in ("canceled", "unavailable"):
        return False
    if delivered_on is not None:
        return delivered_on > estimated_delivery
    return today > estimated_delivery


__all__ = [
    "Decision",
    "RULE_VERSION",
    "decide_cancel",
    "decide_return",
    "days_since_delivery",
    "is_late",
]
