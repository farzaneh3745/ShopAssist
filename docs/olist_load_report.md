# Olist full dataset load report (#6)

Loaded by Lokesh on 26 Dec 2026 with `scripts/load_olist.py` into a local
SQLite database (`data/shopassist.db`, git-ignored, not committed).

## Source and licence

Original dataset: Olist Brazilian E-Commerce Public Dataset by Olist
(Kaggle: `olistbr/brazilian-ecommerce`), CC BY-NC-SA 4.0 — non-commercial
university use only, attribution required. The six CSVs used for this load
were downloaded from the public Hugging Face mirror
`aviahYadler/Olist_Ecommerce_Dataset` of that Kaggle dataset, not directly
from Kaggle. Raw CSVs stay in `data/raw/` on each computer and are never
committed or shared (see `data/raw/README.md`).

## Rows loaded

| Table | Rows |
|---|---|
| olist_orders | 99,441 |
| olist_order_items | 112,650 |
| olist_order_payments | 103,886 |
| olist_customers | 99,441 |
| olist_products | 32,951 |
| product_category_name_translation | 71 |

Order statuses: delivered 96,478; shipped 1,107; canceled 625;
unavailable 609; invoiced 314; processing 301; created 5; approved 2.
Purchase timestamps span 2016-09-04 to 2018-10-17; all "days ago"
calculations use the fixed simulation date 2018-09-01 (Proposal §5).

## Data-quality checks (Proposal §12)

| Check | Expected | Found |
|---|---|---|
| Orders | 99,441 | 99,441 |
| Delivered without delivery date | 8 | 8 |
| Orders without approval date | 14 | 160 total, of which 14 delivered (141 canceled, 5 created) |
| Carrier date before approval date | ~1,350 | 1,359 |

Note on the approval-date count: the loader counts every order with an
empty `order_approved_at` (160). The proposal's 14 matches the delivered
subset exactly, so the difference is counting scope, not different data.
Orders with missing/odd dates are not decided automatically — they go to
staff (R6, see `docs/rules_v1.md`).

## Checks against the full database

- All 13 unique order IDs used in Sharani's 20 scenarios
  (`tests/scenarios/scenarios_v1.csv`) exist in `olist_orders` with the
  expected statuses (processing/approved/shipped/delivered/canceled) and
  delivery dates. One label difference: scenario 7 says "delivered
  14 days ago", but its real delivery date 2018-08-17 is 15 days before
  the simulation date 2018-09-01, so on the full data the backend opens a
  staff ticket (R5) instead of allowing the return (R3). The seeded demo
  database sets the scenario dates exactly, so the scenario tests still
  pass; the team may want to relabel scenario 7.
- Backend previews on the full data (test customer linked to each order's
  real owner, on a copy of the DB, nothing changed): cancel processing →
  allow R1; return delivered 2018-08-26 → allow R3; disputed return
  delivered 2018-08-16 → ticket R5; delivered with no delivery date →
  ticket R6; return delivered 2018-08-11 → reject R4 naming the 14-day
  rule; cancel shipped → reject R2.
- The demo logins (`customer1`/`customer2`) own no orders in the full
  database — their demo customer IDs only exist in the seeded demo DB.
  A demo on the full data needs a login linked to a real
  `customer_unique_id`.
- Full test suite after the load: 84 passed.

## Reproduce

```bash
# put the six CSVs in data/raw/ (see data/raw/README.md), then:
python scripts/load_olist.py --raw-dir data/raw --db data/shopassist.db
```

The loader prints the row counts and data-quality report and writes the
same report to `data/shopassist.load_report.json` (git-ignored).
