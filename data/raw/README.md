# data/raw — Olist CSVs (not committed)

Download the Brazilian E-Commerce Public Dataset by Olist from Kaggle
(https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and unzip
the CSVs into this folder. You need these six files:

- `olist_orders_dataset.csv`
- `olist_order_items_dataset.csv`
- `olist_order_payments_dataset.csv`
- `olist_customers_dataset.csv`
- `olist_products_dataset.csv`
- `product_category_name_translation.csv`

(Reviews, sellers and geolocation are not used by ShopAssist.)

Then build the database with one command from the repo root:

```bash
python scripts/load_olist.py --raw-dir data/raw --db data/shopassist.db
```

This folder and the `.db` file are git-ignored. The dataset is
CC BY-NC-SA 4.0 — non-commercial university use only, attribution to
Olist in the README. Do not share the raw CSVs yourself.

No Kaggle account handy? The tests and the demo don't need the download:
`python scripts/seed_demo_db.py --db data/demo.db` builds a small DB
from the 20 v0.1 scenario orders instead.
