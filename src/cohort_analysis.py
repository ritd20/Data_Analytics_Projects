"""
cohort_analysis.py
==================
Customer Cohort Analysis — Python + SQL-style pandas operations.

Mirrors the SQL in cohort_analysis.sql exactly, so you can validate
both outputs against each other or run this standalone without a DB.

Output files (written to ./output/):
  - cohort_retention_matrix.csv
  - cohort_heatmap.png
  - cohort_size_bar.png
  - brand_revenue.png
  - product_line_revenue_share.png
  - order_status_split.png
  - top5_brands_profit.png
  - avg_price_by_product_line.png
"""

import os
import warnings
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns

warnings.filterwarnings("ignore")
os.makedirs("output", exist_ok=True)

# ── Styling ───────────────────────────────────────────────────────────────────
PALETTE   = "Blues_d"
BG        = "#F7F9FC"
GRID_CLR  = "#DDE3ED"
ACCENT    = "#2C6FAC"
plt.rcParams.update({
    "figure.facecolor":  BG,
    "axes.facecolor":    BG,
    "axes.edgecolor":    GRID_CLR,
    "axes.grid":         True,
    "grid.color":        GRID_CLR,
    "grid.linewidth":    0.6,
    "font.family":       "sans-serif",
    "axes.titlepad":     12,
    "axes.titlesize":    13,
    "axes.labelsize":    11,
})


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 1 — DATA CLEANING & TRANSFORMATION
# ══════════════════════════════════════════════════════════════════════════════

print("=" * 60)
print("PHASE 1 — Data Cleaning")
print("=" * 60)

data_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "transaction_dataset.csv")
raw = pd.read_csv(data_path, parse_dates=["transaction_date", "product_first_sold_date"])
print(f"Raw rows loaded : {len(raw):,}")

# ── Null audit ────────────────────────────────────────────────────────────────
null_report = raw.isnull().sum().rename("null_count").to_frame()
null_report["null_pct"] = (null_report["null_count"] / len(raw) * 100).round(2)
print("\nNull audit:\n", null_report[null_report["null_count"] > 0])

# ── Duplicate check ───────────────────────────────────────────────────────────
dupes = raw.duplicated(subset="transaction_id").sum()
print(f"\nDuplicate transaction_ids: {dupes}")

# ── Clean ─────────────────────────────────────────────────────────────────────
df = raw.copy()

# Strip and normalise strings
for col in ["order_status", "brand", "product_line"]:
    df[col] = df[col].str.strip().str.upper()
for col in ["product_class", "product_size"]:
    df[col] = df[col].str.strip().str.lower()

# Cast numerics
df["list_price"]    = pd.to_numeric(df["list_price"],    errors="coerce")
df["standard_cost"] = pd.to_numeric(df["standard_cost"], errors="coerce")

# Drop rows missing critical columns
critical = ["customer_id", "transaction_date", "order_status", "list_price", "standard_cost"]
before = len(df)
df = df.dropna(subset=critical)
df = df[(df["list_price"] > 0) & (df["standard_cost"] > 0)]
print(f"\nRows dropped (nulls / bad prices) : {before - len(df):,}")

# Derived column
df["profit"] = df["list_price"] - df["standard_cost"]

# Keep a full copy (all statuses) for Insight 4, then filter to Approved
df_all    = df.copy()
df_clean  = df[df["order_status"] == "APPROVED"].reset_index(drop=True)
print(f"Rows after cleaning (Approved only): {len(df_clean):,}")
print(f"Unique customers : {df_clean['customer_id'].nunique():,}")


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 2 — COHORT CONSTRUCTION & RETENTION MATRIX
# ══════════════════════════════════════════════════════════════════════════════

print("\n" + "=" * 60)
print("PHASE 2 — Cohort Analysis")
print("=" * 60)

# Step 1: cohort month per customer = month of first purchase
cohorts = (
    df_clean.groupby("customer_id")["transaction_date"]
    .min()
    .reset_index()
    .rename(columns={"transaction_date": "first_purchase_date"})
)
cohorts["cohort_month"] = cohorts["first_purchase_date"].dt.to_period("M")

# Step 2: merge cohort month back onto transactions; compute cohort_index
df_tagged = df_clean.merge(cohorts[["customer_id", "cohort_month"]], on="customer_id")
df_tagged["txn_month"]    = df_tagged["transaction_date"].dt.to_period("M")
df_tagged["cohort_index"] = (
    df_tagged["txn_month"].astype(int) - df_tagged["cohort_month"].astype(int)
)

# Step 3: distinct active customers per cohort × index
activity = (
    df_tagged.groupby(["cohort_month", "cohort_index"])["customer_id"]
    .nunique()
    .reset_index(name="active_customers")
)

# Step 4: cohort sizes
cohort_sizes = (
    cohorts.groupby("cohort_month")["customer_id"]
    .nunique()
    .reset_index(name="cohort_size")
)

# Step 5: join and compute retention %
retention = activity.merge(cohort_sizes, on="cohort_month")
retention["retention_pct"] = (
    retention["active_customers"] / retention["cohort_size"] * 100
).round(2)

# Step 6: pivot to wide matrix
matrix = retention.pivot(index="cohort_month", columns="cohort_index", values="retention_pct")
matrix.index = matrix.index.astype(str)
matrix.columns = [f"M+{c}" for c in matrix.columns]

print("\nRetention matrix shape:", matrix.shape)
print(matrix.to_string())

matrix.to_csv("output/cohort_retention_matrix.csv")
print("\n-> Saved: output/cohort_retention_matrix.csv")

# ── Key retention observations ────────────────────────────────────────────────
long = retention.copy()
long["cohort_month_str"] = long["cohort_month"].astype(str)

# Best cohort at M+3 (≈ 90 days)
idx3 = long[long["cohort_index"] == 3]["retention_pct"].idxmax()
best_90 = long.loc[idx3]
print(f"\nBest 90-day retention  : {best_90['cohort_month_str']} -> {best_90['retention_pct']:.1f}%")

# Best cohort at M+6 (≈ 180 days)
idx6 = long[long["cohort_index"] == 6]["retention_pct"].idxmax()
best_180 = long.loc[idx6]
print(f"Best 180-day retention : {best_180['cohort_month_str']} -> {best_180['retention_pct']:.1f}%")


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 3 — BUSINESS INSIGHTS
# ══════════════════════════════════════════════════════════════════════════════

print("\n" + "=" * 60)
print("PHASE 3 — Business Insights")
print("=" * 60)

# Insight 1 — Distinct brands
brands = df_clean["brand"].dropna().unique()
print(f"\nInsight 1 — Distinct brands ({len(brands)}): {sorted(brands)}")

# Insight 2 — Total sales by brand
brand_sales = (
    df_clean.dropna(subset=["brand"])
    .groupby("brand")
    .agg(
        transaction_count=("transaction_id", "count"),
        total_revenue    =("list_price",      "sum"),
        total_profit     =("profit",          "sum"),
    )
    .assign(profit_margin_pct=lambda x: (x["total_profit"] / x["total_revenue"] * 100).round(2))
    .sort_values("total_revenue", ascending=False)
    .reset_index()
)
print("\nInsight 2 — Revenue by brand:\n", brand_sales.to_string(index=False))

# Insight 3 — Unique customers
print(f"\nInsight 3 — Unique customers: {df_clean['customer_id'].nunique():,}")

# Insight 4 — Approved vs Unapproved (uses df_all)
order_status_split = (
    df_all.groupby("order_status")
    .size()
    .reset_index(name="count")
    .assign(pct=lambda x: (x["count"] / x["count"].sum() * 100).round(2))
)
print("\nInsight 4 — Order status split:\n", order_status_split.to_string(index=False))

# Insight 5 — Avg list price by product line
pl_avg = (
    df_clean.dropna(subset=["product_line"])
    .groupby("product_line")
    .agg(
        transaction_count =("transaction_id", "count"),
        avg_list_price    =("list_price",      "mean"),
        avg_standard_cost =("standard_cost",   "mean"),
        avg_profit        =("profit",          "mean"),
    )
    .round(2)
    .sort_values("avg_list_price", ascending=False)
    .reset_index()
)
print("\nInsight 5 — Avg list price by product line:\n", pl_avg.to_string(index=False))

# Insight 6 — Top 5 profitable brands
top5_brands = (
    df_clean.dropna(subset=["brand"])
    .groupby("brand")
    .agg(total_profit=("profit", "sum"), total_revenue=("list_price", "sum"))
    .assign(profit_margin_pct=lambda x: (x["total_profit"] / x["total_revenue"] * 100).round(2))
    .nlargest(5, "total_profit")
    .reset_index()
)
print("\nInsight 6 — Top 5 profitable brands:\n", top5_brands.to_string(index=False))

# Insight 7 — Top 5 profitable products
top5_products = (
    df_clean.groupby("product_id")
    .agg(times_sold=("transaction_id", "count"), total_profit=("profit", "sum"), avg_profit=("profit", "mean"))
    .nlargest(5, "total_profit")
    .reset_index()
)
print("\nInsight 7 — Top 5 profitable products:\n", top5_products.to_string(index=False))

# Insight 8 — High-markup products
high_markup = df_clean[df_clean["list_price"] > 2 * df_clean["standard_cost"]].copy()
high_markup["markup_ratio"] = (high_markup["list_price"] / high_markup["standard_cost"]).round(2)
print(f"\nInsight 8 — High-markup transactions (list > 2x cost): {len(high_markup):,}")

# Insight 9 — Revenue share by product line
pl_revenue = (
    df_clean.dropna(subset=["product_line"])
    .groupby("product_line")["list_price"]
    .sum()
    .reset_index(name="total_revenue")
    .assign(revenue_share_pct=lambda x: (x["total_revenue"] / x["total_revenue"].sum() * 100).round(2))
    .sort_values("total_revenue", ascending=False)
)
print("\nInsight 9 — Revenue share by product line:\n", pl_revenue.to_string(index=False))

# Insight 10 — Customer spending summary
cust_spend = (
    df_clean.groupby("customer_id")
    .agg(total_transactions=("transaction_id", "count"), total_spend=("list_price", "sum"), avg_profit=("profit", "mean"))
    .sort_values("total_spend", ascending=False)
    .reset_index()
)
print(f"\nInsight 10 — Customer spending (top 5):\n{cust_spend.head(5).to_string(index=False)}")

# Insight 11 — High-engagement customers (bought from all product lines)
all_lines = df_clean["product_line"].dropna().nunique()
high_eng = (
    df_clean.dropna(subset=["product_line"])
    .groupby("customer_id")["product_line"]
    .nunique()
    .reset_index(name="distinct_lines")
)
high_eng = high_eng[high_eng["distinct_lines"] == all_lines]
print(f"\nInsight 11 — High-engagement customers (all {all_lines} product lines): {len(high_eng):,}")


# ══════════════════════════════════════════════════════════════════════════════
# VISUALIZATIONS
# ══════════════════════════════════════════════════════════════════════════════

print("\n" + "=" * 60)
print("Generating visualizations …")
print("=" * 60)

# ── 1. Cohort retention heatmap ───────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(14, 6))
mask = matrix.isnull()
sns.heatmap(
    matrix,
    annot=True, fmt=".1f",
    cmap="YlGnBu",
    linewidths=0.4, linecolor=BG,
    mask=mask,
    ax=ax,
    cbar_kws={"label": "Retention %", "shrink": 0.8},
    annot_kws={"size": 8},
)
ax.set_title("Customer Cohort Retention Matrix (%)", fontweight="bold")
ax.set_xlabel("Months Since First Purchase")
ax.set_ylabel("Cohort (Acquisition Month)")
plt.tight_layout()
plt.savefig("output/cohort_heatmap.png", dpi=150)
plt.close()
print("-> Saved: output/cohort_heatmap.png")


# ── 2. Cohort sizes ───────────────────────────────────────────────────────────
cs = cohort_sizes.copy()
cs["cohort_month"] = cs["cohort_month"].astype(str)

fig, ax = plt.subplots(figsize=(10, 4))
bars = ax.bar(cs["cohort_month"], cs["cohort_size"], color=ACCENT, edgecolor="white", width=0.6)
ax.bar_label(bars, padding=3, fontsize=8)
ax.set_title("Cohort Sizes — New Customers per Month", fontweight="bold")
ax.set_xlabel("Cohort Month")
ax.set_ylabel("Customers Acquired")
plt.xticks(rotation=30, ha="right")
plt.tight_layout()
plt.savefig("output/cohort_size_bar.png", dpi=150)
plt.close()
print("-> Saved: output/cohort_size_bar.png")


# ── 3. Brand revenue ──────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(10, 5))
colors = sns.color_palette("Blues_r", len(brand_sales))
bars = ax.barh(brand_sales["brand"], brand_sales["total_revenue"], color=colors, edgecolor="white")
ax.bar_label(bars, labels=[f"${v:,.0f}" for v in brand_sales["total_revenue"]], padding=4, fontsize=8)
ax.set_title("Total Revenue by Brand", fontweight="bold")
ax.set_xlabel("Revenue ($)")
ax.set_ylabel("")
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))
plt.tight_layout()
plt.savefig("output/brand_revenue.png", dpi=150)
plt.close()
print("-> Saved: output/brand_revenue.png")


# ── 4. Revenue share by product line (pie) ───────────────────────────────────
fig, ax = plt.subplots(figsize=(7, 7))
wedge_colors = sns.color_palette("Blues", len(pl_revenue))
wedges, texts, autotexts = ax.pie(
    pl_revenue["total_revenue"],
    labels=pl_revenue["product_line"],
    autopct="%1.1f%%",
    colors=wedge_colors,
    startangle=140,
    wedgeprops={"edgecolor": "white", "linewidth": 1.5},
)
for at in autotexts:
    at.set_fontsize(10)
ax.set_title("Revenue Share by Product Line", fontweight="bold", pad=20)
plt.tight_layout()
plt.savefig("output/product_line_revenue_share.png", dpi=150)
plt.close()
print("-> Saved: output/product_line_revenue_share.png")


# ── 5. Order status split (bar) ───────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(6, 4))
colors_os = [ACCENT, "#C0D8EF"]
bars = ax.bar(order_status_split["order_status"], order_status_split["count"],
              color=colors_os, edgecolor="white", width=0.4)
ax.bar_label(bars, labels=[f"{p:.1f}%" for p in order_status_split["pct"]], padding=4)
ax.set_title("Approved vs Unapproved Orders", fontweight="bold")
ax.set_ylabel("Transaction Count")
ax.set_xlabel("")
plt.tight_layout()
plt.savefig("output/order_status_split.png", dpi=150)
plt.close()
print("-> Saved: output/order_status_split.png")


# ── 6. Top 5 profitable brands ────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(8, 4))
colors_t5 = sns.color_palette("Blues_r", 5)
bars = ax.barh(top5_brands["brand"], top5_brands["total_profit"], color=colors_t5, edgecolor="white")
ax.bar_label(bars, labels=[f"${v:,.0f}" for v in top5_brands["total_profit"]], padding=4, fontsize=9)
ax.set_title("Top 5 Brands by Total Profit", fontweight="bold")
ax.set_xlabel("Total Profit ($)")
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))
plt.tight_layout()
plt.savefig("output/top5_brands_profit.png", dpi=150)
plt.close()
print("-> Saved: output/top5_brands_profit.png")


# ── 7. Avg list price by product line ─────────────────────────────────────────
fig, ax = plt.subplots(figsize=(8, 4))
x = np.arange(len(pl_avg))
w = 0.35
b1 = ax.bar(x - w/2, pl_avg["avg_list_price"],  width=w, label="Avg List Price",    color=ACCENT,   edgecolor="white")
b2 = ax.bar(x + w/2, pl_avg["avg_standard_cost"], width=w, label="Avg Standard Cost", color="#C0D8EF", edgecolor="white")
ax.set_xticks(x)
ax.set_xticklabels(pl_avg["product_line"], rotation=15)
ax.set_title("Avg List Price vs Standard Cost by Product Line", fontweight="bold")
ax.set_ylabel("Price ($)")
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${y:,.0f}"))
ax.legend()
plt.tight_layout()
plt.savefig("output/avg_price_by_product_line.png", dpi=150)
plt.close()
print("-> Saved: output/avg_price_by_product_line.png")

print("\n* All done. Outputs written to ./output/")
