"""
generate_data.py
Generates synthetic e-commerce transaction data matching the original project schema.
Output: transaction_dataset.csv (20,000 rows)
"""

import pandas as pd
import numpy as np
from datetime import date, timedelta
import random

SEED = 42
np.random.seed(SEED)
random.seed(SEED)

N_TRANSACTIONS = 20_000
N_CUSTOMERS     = 4_000   # enough churn to make cohorts meaningful
N_PRODUCTS      = 250

BRANDS = ["Solex", "Trek Bicycles", "OHM Cycles", "Norco Bicycles", "Giant Bicycles", "WeareA2B"]
PRODUCT_LINES = ["Standard", "Road", "Mountain", "Touring"]
PRODUCT_CLASSES = ["low", "medium", "high"]
PRODUCT_SIZES = ["small", "medium", "large"]
ORDER_STATUSES = ["Approved", "Unapproved"]

START_DATE = date(2017, 1, 1)
END_DATE   = date(2017, 12, 31)
DATE_RANGE = (END_DATE - START_DATE).days


# ── Products ──────────────────────────────────────────────────────────────────
product_ids = list(range(1, N_PRODUCTS + 1))
products = pd.DataFrame({
    "product_id":    product_ids,
    "brand":         np.random.choice(BRANDS, N_PRODUCTS),
    "product_line":  np.random.choice(PRODUCT_LINES, N_PRODUCTS),
    "product_class": np.random.choice(PRODUCT_CLASSES, N_PRODUCTS),
    "product_size":  np.random.choice(PRODUCT_SIZES, N_PRODUCTS),
})

# Costs driven by class
class_base = {"low": (200, 400), "medium": (400, 800), "high": (800, 1500)}
standard_costs, list_prices = [], []
for cls in products["product_class"]:
    lo, hi = class_base[cls]
    cost = round(np.random.uniform(lo, hi), 2)
    markup = np.random.uniform(1.3, 2.8)          # some products exceed 2x — insight #8
    standard_costs.append(cost)
    list_prices.append(round(cost * markup, 2))

products["standard_cost"] = standard_costs
products["list_price"]     = list_prices

first_sold_offsets = np.random.randint(-365 * 3, 0, N_PRODUCTS)
products["product_first_sold_date"] = [
    START_DATE + timedelta(days=int(o)) for o in first_sold_offsets
]


# ── Customer acquisition curve ────────────────────────────────────────────────
# New customers skew toward early months so later cohorts have fewer members
# (realistic acquisition taper)
customer_ids = list(range(1001, 1001 + N_CUSTOMERS))
acq_offsets = np.random.exponential(scale=180, size=N_CUSTOMERS).astype(int)
acq_offsets = np.clip(acq_offsets, 0, DATE_RANGE)
customer_acq_date = {
    cid: START_DATE + timedelta(days=int(off))
    for cid, off in zip(customer_ids, acq_offsets)
}


# ── Transactions ──────────────────────────────────────────────────────────────
# Each customer's first transaction lands on their acquisition date;
# subsequent transactions follow a decaying probability (retention drop-off).
rows = []
txn_id = 1

for cid in customer_ids:
    acq = customer_acq_date[cid]
    days_left = (END_DATE - acq).days
    if days_left < 0:
        continue

    # Force at least one transaction (acquisition event)
    n_txns = 1 + np.random.geometric(p=0.20)   # geometric models repeat purchase
    n_txns = min(n_txns, days_left + 1)

    # First txn on or very near acquisition date
    offsets = sorted(np.random.choice(range(days_left + 1), size=n_txns, replace=False))

    for off in offsets:
        txn_date = acq + timedelta(days=int(off))
        prod = products.sample(1).iloc[0]
        rows.append({
            "transaction_id":         txn_id,
            "product_id":             prod["product_id"],
            "customer_id":            cid,
            "transaction_date":       txn_date.strftime("%Y-%m-%d"),
            "online_order":           np.random.choice([True, False], p=[0.65, 0.35]),
            "order_status":           np.random.choice(ORDER_STATUSES, p=[0.90, 0.10]),
            "brand":                  prod["brand"],
            "product_line":           prod["product_line"],
            "product_class":          prod["product_class"],
            "product_size":           prod["product_size"],
            "list_price":             prod["list_price"],
            "standard_cost":          prod["standard_cost"],
            "product_first_sold_date": prod["product_first_sold_date"].strftime("%Y-%m-%d"),
        })
        txn_id += 1

df = pd.DataFrame(rows).head(N_TRANSACTIONS)

# Inject ~2% nulls in non-key columns to make cleaning meaningful
for col in ["brand", "product_line", "product_class", "product_size"]:
    null_idx = df.sample(frac=0.02).index
    df.loc[null_idx, col] = np.nan

# online_order is bool — cast to object first to accept None
df["online_order"] = df["online_order"].astype(object)
null_idx = df.sample(frac=0.02).index
df.loc[null_idx, "online_order"] = None

df.to_csv("/home/claude/cohort_analysis/transaction_dataset.csv", index=False)
print(f"Generated {len(df):,} rows → transaction_dataset.csv")
print(df.dtypes)
print(df.head(3))
