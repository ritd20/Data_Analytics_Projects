# Cohort_Analysis_Project
> End-to-end cohort analysis built from scratch: synthetic data, SQL Server cleaning, Python analytics, and Matplotlib visualisations.
---

## Project Structure

```
Data_Analytics_Projects/
├── data/                  # Synthetic transaction dataset (20k rows)
├── sql/                   # SQL Server queries — cleaning, cohorts, insights
├── src/                   # Python scripts
│   ├── generate_data.py   # Synthetic data generator
│   └── cohort_analysis.py # Full analysis + visualisations
├── assets/                # Charts and visualisations
├── requirements.txt       # Python dependencies
└── README.md
```
---

## Methodology

### Phase 1 — Data Cleaning & Transformation
Null audit, type casting, string normalisation, deduplication, and filtering to approved orders only.

### Phase 2 — Cohort Analysis
Customers grouped by their first purchase month. Retention tracked monthly from M+0 through M+11.

### Phase 3 — Business Insights
Brand profitability, product line revenue share, high-markup products, and customer spending tiers.

---

## Key Findings

![Cohort Retention Heatmap](assets/cohort_heatmap.png)

- Strongest 90-day retention cohort peaked at ~56%
- Touring is the highest revenue product line at ~29% share
- ~57% of transactions involve products priced at more than 2x their cost

![Brand Revenue](assets/brand_revenue.png)

![Product Line Revenue Share](assets/product_line_revenue_share.png)

---

## How to Run

```bash
# Install dependencies
pip install -r requirements.txt

# Generate synthetic data
python src/generate_data.py

# Run full analysis (outputs charts to assets/)
python src/cohort_analysis.py
```

For SQL: load `data/transaction_dataset.csv` into SQL Server as `dbo.transactions_raw`, then run `sql/cohort_analysis.sql` phase by phase.

---

## Tech Stack

- **Python** — pandas, NumPy, Matplotlib, Seaborn
- **SQL** — SQL Server (T-SQL)
- **Data** — Synthetic, generated via NumPy
