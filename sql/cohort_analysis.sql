-- ============================================================
-- Customer Cohort Analysis  |  SQL Server
-- ============================================================
-- Run order:
--   1. Phase 1 — Data Cleaning & Staging
--   2. Phase 2 — Cohort Construction & Retention Matrix
--   3. Phase 3 — Business Insights
-- ============================================================


-- ============================================================
-- PHASE 1: DATA CLEANING & STAGING
-- ============================================================

-- Drop and recreate staging table
IF OBJECT_ID('dbo.transactions_clean', 'U') IS NOT NULL
    DROP TABLE dbo.transactions_clean;

-- Load raw CSV into a staging table first (adjust path as needed):
-- BULK INSERT dbo.transactions_raw FROM 'C:\path\to\transaction_dataset.csv'
-- WITH (FIRSTROW=2, FIELDTERMINATOR=',', ROWTERMINATOR='\n', TABLOCK);

-- Clean version: drop nulls in critical columns, cast types, filter to Approved only
SELECT
    CAST(transaction_id    AS INT)          AS transaction_id,
    CAST(product_id        AS INT)          AS product_id,
    CAST(customer_id       AS INT)          AS customer_id,
    CAST(transaction_date  AS DATE)         AS transaction_date,
    CAST(online_order      AS BIT)          AS online_order,
    UPPER(LTRIM(RTRIM(order_status)))       AS order_status,
    UPPER(LTRIM(RTRIM(brand)))              AS brand,
    UPPER(LTRIM(RTRIM(product_line)))       AS product_line,
    LOWER(LTRIM(RTRIM(product_class)))      AS product_class,
    LOWER(LTRIM(RTRIM(product_size)))       AS product_size,
    CAST(list_price        AS DECIMAL(10,2)) AS list_price,
    CAST(standard_cost     AS DECIMAL(10,2)) AS standard_cost,
    CAST(product_first_sold_date AS DATE)   AS product_first_sold_date,
    -- Derived: profit per transaction
    CAST(list_price AS DECIMAL(10,2))
        - CAST(standard_cost AS DECIMAL(10,2))  AS profit
INTO dbo.transactions_clean
FROM dbo.transactions_raw
WHERE
    -- Drop rows with nulls in columns required for cohort logic
    customer_id       IS NOT NULL
    AND transaction_date IS NOT NULL
    AND order_status  IS NOT NULL
    -- Keep only Approved orders for retention analysis
    AND UPPER(LTRIM(RTRIM(order_status))) = 'APPROVED'
    -- Sanity check: price must be positive
    AND CAST(list_price AS DECIMAL(10,2)) > 0
    AND CAST(standard_cost AS DECIMAL(10,2)) > 0;


-- ── Null audit (run before the SELECT INTO above to review) ──
SELECT
    SUM(CASE WHEN customer_id      IS NULL THEN 1 ELSE 0 END) AS null_customer_id,
    SUM(CASE WHEN transaction_date IS NULL THEN 1 ELSE 0 END) AS null_txn_date,
    SUM(CASE WHEN brand            IS NULL THEN 1 ELSE 0 END) AS null_brand,
    SUM(CASE WHEN product_line     IS NULL THEN 1 ELSE 0 END) AS null_product_line,
    SUM(CASE WHEN online_order     IS NULL THEN 1 ELSE 0 END) AS null_online_order,
    COUNT(*)                                                   AS total_rows
FROM dbo.transactions_raw;

-- ── Duplicate check ──
SELECT
    transaction_id,
    COUNT(*) AS cnt
FROM dbo.transactions_raw
GROUP BY transaction_id
HAVING COUNT(*) > 1;


-- ============================================================
-- PHASE 2: COHORT CONSTRUCTION & RETENTION MATRIX
-- ============================================================

-- Step 1: First purchase date per customer (defines their cohort)
IF OBJECT_ID('dbo.customer_cohorts', 'U') IS NOT NULL
    DROP TABLE dbo.customer_cohorts;

SELECT
    customer_id,
    MIN(transaction_date)                              AS first_purchase_date,
    DATEFROMPARTS(
        YEAR(MIN(transaction_date)),
        MONTH(MIN(transaction_date)),
        1)                                             AS cohort_month
INTO dbo.customer_cohorts
FROM dbo.transactions_clean
GROUP BY customer_id;


-- Step 2: Tag every transaction with cohort month and elapsed months
IF OBJECT_ID('dbo.cohort_tagged', 'U') IS NOT NULL
    DROP TABLE dbo.cohort_tagged;

SELECT
    t.transaction_id,
    t.customer_id,
    t.transaction_date,
    c.cohort_month,
    -- Elapsed months since first purchase (0 = acquisition month)
    DATEDIFF(MONTH, c.cohort_month,
        DATEFROMPARTS(YEAR(t.transaction_date), MONTH(t.transaction_date), 1)
    )                                                   AS cohort_index
INTO dbo.cohort_tagged
FROM dbo.transactions_clean  t
JOIN dbo.customer_cohorts    c ON t.customer_id = c.customer_id;


-- Step 3: Distinct active customers per cohort × cohort_index
IF OBJECT_ID('dbo.cohort_activity', 'U') IS NOT NULL
    DROP TABLE dbo.cohort_activity;

SELECT
    cohort_month,
    cohort_index,
    COUNT(DISTINCT customer_id) AS active_customers
INTO dbo.cohort_activity
FROM dbo.cohort_tagged
GROUP BY cohort_month, cohort_index;


-- Step 4: Cohort sizes (customers acquired per cohort month)
IF OBJECT_ID('dbo.cohort_sizes', 'U') IS NOT NULL
    DROP TABLE dbo.cohort_sizes;

SELECT
    cohort_month,
    COUNT(DISTINCT customer_id) AS cohort_size
INTO dbo.cohort_sizes
FROM dbo.customer_cohorts
GROUP BY cohort_month;


-- Step 5: Retention matrix — percentage of cohort still active at each index
--
-- Rows   = cohort month (acquisition month)
-- Cols   = cohort_index (0, 1, 2, … months since acquisition)
-- Values = retention % = active_customers / cohort_size * 100
--
-- This query produces the long (tidy) form; pivot in Python for the heatmap.

SELECT
    a.cohort_month,
    a.cohort_index,
    a.active_customers,
    s.cohort_size,
    CAST(a.active_customers AS FLOAT) / s.cohort_size * 100  AS retention_pct
FROM dbo.cohort_activity  a
JOIN dbo.cohort_sizes     s ON a.cohort_month = s.cohort_month
ORDER BY a.cohort_month, a.cohort_index;


-- ── Pivot: wide form for direct inspection in SSMS ───────────
-- Adjust the FOR clause if your data spans different month counts.
SELECT
    cohort_month,
    cohort_size,
    [0]  AS month_0,
    [1]  AS month_1,
    [2]  AS month_2,
    [3]  AS month_3,
    [4]  AS month_4,
    [5]  AS month_5,
    [6]  AS month_6,
    [7]  AS month_7,
    [8]  AS month_8,
    [9]  AS month_9,
    [10] AS month_10,
    [11] AS month_11
FROM (
    SELECT
        a.cohort_month,
        s.cohort_size,
        a.cohort_index,
        CAST(a.active_customers AS FLOAT) / s.cohort_size * 100  AS retention_pct
    FROM dbo.cohort_activity  a
    JOIN dbo.cohort_sizes     s ON a.cohort_month = s.cohort_month
) src
PIVOT (
    MAX(retention_pct)
    FOR cohort_index IN ([0],[1],[2],[3],[4],[5],[6],[7],[8],[9],[10],[11])
) pvt
ORDER BY cohort_month;


-- ============================================================
-- PHASE 3: BUSINESS INSIGHTS
-- ============================================================

-- ── Insight 1: Distinct brands ────────────────────────────────
SELECT DISTINCT brand
FROM dbo.transactions_clean
WHERE brand IS NOT NULL
ORDER BY brand;


-- ── Insight 2: Total sales by brand ──────────────────────────
SELECT
    brand,
    COUNT(*)                       AS transaction_count,
    SUM(list_price)                AS total_revenue,
    SUM(profit)                    AS total_profit,
    ROUND(SUM(profit)
        / NULLIF(SUM(list_price), 0) * 100, 2)  AS profit_margin_pct
FROM dbo.transactions_clean
WHERE brand IS NOT NULL
GROUP BY brand
ORDER BY total_revenue DESC;


-- ── Insight 3: Unique customers ───────────────────────────────
SELECT COUNT(DISTINCT customer_id) AS unique_customers
FROM dbo.transactions_clean;


-- ── Insight 4: Approved vs Unapproved (from raw, before filter)
SELECT
    order_status,
    COUNT(*)                        AS transaction_count,
    ROUND(COUNT(*) * 100.0
        / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM dbo.transactions_raw
GROUP BY order_status;


-- ── Insight 5: Average list price by product line ─────────────
SELECT
    product_line,
    COUNT(*)                         AS transaction_count,
    ROUND(AVG(list_price), 2)        AS avg_list_price,
    ROUND(AVG(standard_cost), 2)     AS avg_standard_cost,
    ROUND(AVG(profit), 2)            AS avg_profit
FROM dbo.transactions_clean
WHERE product_line IS NOT NULL
GROUP BY product_line
ORDER BY avg_list_price DESC;


-- ── Insight 6: Top 5 most profitable brands ───────────────────
SELECT TOP 5
    brand,
    SUM(profit)                                                AS total_profit,
    ROUND(SUM(profit) / NULLIF(SUM(list_price),0) * 100, 2)  AS profit_margin_pct
FROM dbo.transactions_clean
WHERE brand IS NOT NULL
GROUP BY brand
ORDER BY total_profit DESC;


-- ── Insight 7: Top 5 most profitable products ────────────────
SELECT TOP 5
    product_id,
    COUNT(*)            AS times_sold,
    SUM(profit)         AS total_profit,
    AVG(profit)         AS avg_profit_per_txn
FROM dbo.transactions_clean
GROUP BY product_id
ORDER BY total_profit DESC;


-- ── Insight 8: High-markup products (list_price > 2x cost) ───
SELECT
    product_id,
    brand,
    product_line,
    list_price,
    standard_cost,
    ROUND(list_price / NULLIF(standard_cost, 0), 2)  AS markup_ratio,
    profit
FROM dbo.transactions_clean
WHERE list_price > 2 * standard_cost
ORDER BY markup_ratio DESC;


-- ── Insight 9: Revenue contribution by product line ───────────
SELECT
    product_line,
    SUM(list_price)                                            AS total_revenue,
    ROUND(SUM(list_price)
        / SUM(SUM(list_price)) OVER () * 100, 2)              AS revenue_share_pct
FROM dbo.transactions_clean
WHERE product_line IS NOT NULL
GROUP BY product_line
ORDER BY total_revenue DESC;


-- ── Insight 10: Customer spending analysis ────────────────────
SELECT
    customer_id,
    COUNT(*)            AS total_transactions,
    SUM(list_price)     AS total_spend,
    ROUND(AVG(profit), 2) AS avg_profit_per_txn
FROM dbo.transactions_clean
GROUP BY customer_id
ORDER BY total_spend DESC;


-- ── Insight 11: High-engagement customers ────────────────────
-- Customers who purchased from every distinct product line
SELECT
    customer_id,
    COUNT(DISTINCT product_line) AS distinct_product_lines
FROM dbo.transactions_clean
WHERE product_line IS NOT NULL
GROUP BY customer_id
HAVING COUNT(DISTINCT product_line) = (
    SELECT COUNT(DISTINCT product_line)
    FROM dbo.transactions_clean
    WHERE product_line IS NOT NULL
)
ORDER BY customer_id;
