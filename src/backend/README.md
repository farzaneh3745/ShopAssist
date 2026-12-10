# Backend — Lokesh's part (v0.1, 9 Dec 2026)

Database, rules engine and change history.

- `rules.py` — pure R1–R10 engine from `docs/rules_v1.md` (simulation date 2018-09-01). No DB, no Gemini.
- `backend.py` — the only place decisions are made. Ownership (R8) on every request, decide → confirm → execute with a re-check before acting, idempotency (R9), tickets (R5/R6), staff undo, append-only audit.
- `db.py` — SQLite schema: Olist tables (read-only in the app) + `users`, `rule_versions`, `simulated_order_changes`, `tickets`, `audit_history`.
- `config.py` — simulation date and v1 rule parameters.

## For the chat (Farzaneh)

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backend.backend import Backend

b = Backend("data/demo.db")  # or the real DB from scripts/load_olist.py
user = b.get_user("customer1")
# preview only — no change until confirmed=True
decision = b.handle_request(user, order_id, action="cancel", confirmed=False)
decision = b.handle_request(user, order_id, action="cancel", confirmed=True)
```

Gemini only supplies `(action, order_id, confirmed, disputed)` — it never touches the DB and never decides. Roles come from login only (R10).

## Tests

```bash
python -m pytest -q   # 47 passed, including all 20 scenarios in tests/scenarios/scenarios_v1.csv
```

Scripts: `scripts/load_olist.py` loads the Olist CSVs into SQLite; `scripts/seed_demo_db.py` builds a demo DB from the scenario orders, so tests run without the 126 MB download.
