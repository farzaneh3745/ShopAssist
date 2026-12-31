# Five full journeys (#21)

End-to-end journeys with fixed inputs and expected results, run on the
integrated app (backend + demo database). Simulation date: 2018-09-01.
Before/after order states are checked in `tests/test_journeys.py`.

| # | Journey | Input | Expected | Status |
|---|---------|-------|----------|--------|
| 1 | Accepted return (R3) | customer1 returns `4c217e3c…` (delivered 5 days ago), confirms | Preview allows, no change; after confirm: `return_requested`, 1 change row, audit entry | ✅ Done 29 Dec |
| 2 | Rejected return (R4) | customer1 returns `dc05a07c…` (delivered 20 days ago), confirms anyway | Preview and confirmed request both reject naming R4, 14-day window, 20-day age; order stays `delivered`, no change row, no ticket | ✅ Done 30 Dec |
| 3 | Ticket escalation to staff (R5) | customer1 returns `f419e615…` (15 days), staff1 approves ticket | Ticket opens; after approval order is `return_requested` with change + audit | ✅ Done 31 Dec |
| 4 | Duplicate request (R9) | Same confirmed return sent twice | First carries out, second says already done; exactly 1 change row | Planned |
| 5 | Gemini down → menu (failure + recovery) | Gemini unavailable; customer uses menu baseline for same request | Menu gives same rule decision; order state consistent | Planned |

## Results

### Journey 1 — accepted return (29 Dec 2026)
- Before: `delivered`. Preview: allow, R3, no state change.
- After confirmation: `return_requested`; 1 row in
  `simulated_order_changes` (delivered → return_requested, R3);
  audit history records the return.
- Test: `tests/test_journeys.py::test_journey_1_accepted_return` — pass.

### Journey 2 — rejected return (30 Dec 2026)
- Before: `delivered`. Preview: reject, R4, reason names the
  14-day window and delivery 20 days ago.
- After confirmation anyway: still reject, R4; order stays
  `delivered`; 0 rows in `simulated_order_changes`, 0 tickets.
- Test: `tests/test_journeys.py::test_journey_2_rejected_return` — pass.

### Journey 3 — ticket escalation to staff (31 Dec 2026)
- Before: `delivered`. Preview and confirmed request both ticket
  under R5 (delivered 15 days ago, grey area); no state change,
  0 rows in `simulated_order_changes`.
- Ticket opened for staff; staff1 approves it (GREY_OK).
- After approval: ticket `approved`, order `return_requested`;
  1 change row (delivered → return_requested, R5); audit history:
  ticket_opened → ticket_decided → return (actor staff1).
- Test: `tests/test_journeys.py::test_journey_3_ticket_escalation_to_staff` — pass.
