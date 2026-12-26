# Backend — Lokesh's part (v0.2, updated 26 Dec 2026)

Database, rules engine and change history. Matches the upstream
layout (`src/backend/`, imported as `backend.*` with `src/` on the
path, or `src.backend` from the repo root — Farzaneh's chat/app code).

- `rules.py` — pure R1–R10 engine from `docs/rules_v1.md` (simulation
  date 2018-09-01, return 0–14d allow / 15–16d ticket / 17+d reject).
  `decide_return(..., return_window_days=...)` takes the window from
  the active rule version. No DB, no Gemini.
- `backend.py` — the only place decisions are made. Ownership (R8) on
  every request, decide → confirm → execute with a re-check before
  acting, idempotency (R9), tickets (R5/R6), staff undo, append-only
  audit. **v0.2:** rules are read from the `rule_versions` table
  (#4); `get_active_rules()`, `list_rule_versions()` and admin-only
  `create_rule_version(admin, rules, return_window_days=...)` are the
  admin-editor API (#5); `ticket_detail()`, `list_closed_tickets()`
  and `dashboard_counts()` are the staff-dashboard queries.
- `db.py` — SQLite schema: Olist tables (read-only in the app) +
  `users`, `rule_versions`, `simulated_order_changes`, `tickets`,
  `audit_history`. Parses legacy v1 rules_json and the v2
  `{params, rules}` format.
- `config.py` — simulation date and v1 rule parameters (defaults).

## For the chat (Farzaneh)

```python
from src.backend import Backend   # from repo root, as in app/customer_chat.py

b = Backend("data/demo.db")
user = b.get_user("customer1")
decision = b.handle_request(user, order_id, action="cancel", confirmed=False)
decision = b.handle_request(user, order_id, action="cancel", confirmed=True)
# grey area: decision.outcome == "ticket" -> b.open_ticket(user, order_id, reason, rule_id=decision.rule_id)
```

Gemini only supplies `(action, order_id, confirmed, disputed)` — it
never touches the DB and never decides. Roles come from login only (R10).

## For the admin / staff pages (Sharani)

```python
b.get_active_rules()        # {version, created_at, params, rules}
b.list_rule_versions()      # oldest first, read-only history
b.create_rule_version(admin_user, rules, return_window_days=21)  # -> "v2", admin only
b.list_open_tickets(); b.ticket_detail(ticket_id)
b.list_closed_tickets(); b.dashboard_counts()
b.decide_ticket(staff_user, ticket_id, approve=True, reason_code="goodwill")
b.undo_change(staff_user, order_id); b.history_for_order(order_id)
```

## Tests

```bash
python -m pytest -q
```

Includes the 20 v1 scenarios plus draft scenarios 21–50
(`tests/scenarios/scenarios_21_50_draft.csv`, derived from R1–R10 —
**drafts, not Sharani's**; swap in her CSV when it arrives).

Scripts: `scripts/load_olist.py` loads the Olist CSVs into SQLite;
`scripts/seed_demo_db.py` builds a demo DB from the scenario orders.
