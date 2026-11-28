# Retail customer analytics: SQL data model, cohorts, RFM and churn prediction

Two years of real transactions from a UK online gift wholesaler: 1,067,371 invoice lines, 5,939 registered customers in 41 countries, December 2009 to December 2011 (UCI Online Retail II). The project takes the raw Excel export all the way to decisions a CRM or sales team can act on:

**raw workbook → cleaning rules with an audit trail → normalised SQLite database → SQL analytics → customer segments → churn model validated on a later period**

**Full write-up:** [technical report (PDF)](docs/Retail_Customer_Analytics_Report.pdf), also as a [Word document](docs/Retail_Customer_Analytics_Report.docx).

**Highlights**

- **Data engineering.** 1,067,371 raw lines become 1,027,016 clean lines in a four-table schema with primary keys, foreign keys and CHECK constraints. Every cleaning rule is counted, and the foreign-key check passes.
- **SQL that does the analysis.** Eight queries use CTEs and window functions (`NTILE`, `FIRST_VALUE`, running `SUM() OVER`) for KPIs, cohort retention, RFM scoring, revenue concentration and churn features.
- **Concentration.** The top 10% of customers bring in 63% of net revenue, and the top 1% alone bring in 31%. "Champions" are 25% of customers and 71% of revenue.
- **Churn prediction tested on the future.** Trained on five historical snapshots and tested on a later one (1 Sep 2011), the model reaches ROC-AUC 0.76, against 0.71 for a simple recency rule.
- **Ranking by value at risk** (churn probability × past spend) puts 53% of the spend held by customers who later churned into the top 20% of the call list. Ranking by probability alone puts 14% there.

## Data and cleaning

| Step | Lines |
|---|---|
| Raw invoice lines | 1,067,371 |
| Exact duplicate lines removed | 34,335 |
| Bad-debt adjustment lines removed (invoice "A…") | 6 |
| Zero-price lines and stock write-offs removed | 6,014 |
| **Lines kept** | **1,027,016** |
| … of which returns (cancelled invoices, kept as negative quantities) | 19,104 |
| … of which guest orders without a customer ID (kept for revenue, excluded from customer analytics) | 229,201 |
| … of which postage, fees and vouchers (kept, flagged as non-merchandise) | 5,762 |

Other rules: a product's description is its most frequent one, a customer's country is their most frequent one (13 customers ordered from two countries), and an invoice's date is its earliest timestamp.

## Data model

```mermaid
erDiagram
    CUSTOMERS ||--o{ INVOICES : places
    INVOICES ||--|{ INVOICE_LINES : contains
    PRODUCTS ||--o{ INVOICE_LINES : "appears on"
    CUSTOMERS {
        integer customer_id PK
        text country
    }
    INVOICES {
        text invoice_no PK
        integer customer_id FK "NULL for guest orders"
        text invoice_date
        text country
        integer is_cancellation "0 or 1"
    }
    INVOICE_LINES {
        integer line_id PK
        text invoice_no FK
        text stock_code FK
        integer quantity "not 0"
        real unit_price "greater than 0"
    }
    PRODUCTS {
        text stock_code PK
        text description
        integer is_merchandise "0 or 1"
    }
```

The DDL is in [`sql/schema.sql`](sql/schema.sql), with indexes on the join and filter columns. It is written for SQLite and needs only type changes to run on MySQL.

## SQL analytics

| Query | What it answers | Techniques |
|---|---|---|
| [`monthly_kpis.sql`](sql/monthly_kpis.sql) | Net revenue, returns, orders, active customers and average order value by month | CTE, conditional aggregation |
| [`cohort_retention.sql`](sql/cohort_retention.sql) | Share of each monthly cohort that buys again 1, 2, 3 … months later | CTEs, date arithmetic, `FIRST_VALUE` over aggregates |
| [`rfm.sql`](sql/rfm.sql) | Recency, frequency and monetary value with 1–5 scores | `NTILE` window functions, parameterised snapshot date |
| [`concentration.sql`](sql/concentration.sql) | Cumulative revenue share by customer rank (Pareto curve) | `ROW_NUMBER`, running `SUM() OVER` |
| [`top_products.sql`](sql/top_products.sql) | Best sellers by net sales, share of sales and return rate | window total `SUM() OVER ()` |
| [`country_summary.sql`](sql/country_summary.sql) | Customers and revenue by country | aggregate inside a window function |
| [`churn_features.sql`](sql/churn_features.sql) | 12 behavioural features per customer, using only data before a cutoff | CTEs, date windows relative to a parameter |
| [`active_customers.sql`](sql/active_customers.sql) | Who ordered in the 90 days after the cutoff (the churn label) | parameterised date window |

## Findings

![Monthly overview](results/figures/monthly_overview.png)

- Net merchandise revenue was flat year on year: £9.16M (Dec 2009 – Nov 2010) against £9.33M (Dec 2010 – Nov 2011), +1.9%. Returns were 3.7% of gross sales.
- The business is strongly seasonal. Revenue and active customers peak in October–November ahead of Christmas, and November 2011 was the best month in the data.
- The United Kingdom is 83.5% of revenue. A handful of large wholesale accounts dominate some export markets: three customers in Ireland make up 3.5% of all revenue.

![Revenue concentration](results/figures/revenue_concentration.png)

![RFM segments](results/figures/rfm_segments.png)

Customers are segmented on recency and frequency scores. Champions (25% of customers) generate 71% of revenue. Hibernating customers (26%) generate 3%. The 14% "At risk" segment, frequent buyers who have gone quiet, still holds 9% of revenue and is the natural target for win-back campaigns.

![Cohort retention](results/figures/cohort_retention.png)

For the 2010 cohorts, on average about 20% of new customers buy again three months after their first order, and 17% in month twelve. The bands of darker cells running diagonally are the October–November peaks lifting every cohort at once. The December 2009 cohort looks unusually loyal because the data starts then, so it includes long-standing customers, not just new ones.

## Churn prediction

**Definition.** At a cutoff date, take every customer who ordered in the previous 365 days. They have *churned* if they place no order in the next 90 days. Features use only data before the cutoff.

| Cutoff | Customers | Churn rate | Role |
|---|---|---|---|
| 1 Jun 2010 | 2,684 | 50.2% | training |
| 1 Sep 2010 | 3,299 | 41.6% | training |
| 1 Dec 2010 | 4,239 | 66.8% | training |
| 1 Mar 2011 | 4,260 | 63.1% | training |
| 1 Jun 2011 | 4,324 | 63.3% | validation (model choice) |
| 1 Sep 2011 | 4,324 | 50.4% | **test** |

The churn rate itself is seasonal: a 90-day window starting in September runs into the Christmas peak, so fewer customers lapse than in a window starting in December. That is why the model is tested on a later snapshot rather than a random sample of customers.

**Models.** Logistic regression and gradient boosting were trained on the four training snapshots, and logistic regression was chosen on the June 2011 validation snapshot (PR-AUC 0.850 against 0.839). It was then refit with the validation snapshot added and scored once on September 2011.

| Test snapshot (1 Sep 2011) | ROC-AUC | PR-AUC | Churners reached in top 20% | Churned customers' past spend reached in top 20% |
|---|---|---|---|---|
| Logistic regression | **0.761** | **0.729** | 30.2% | 14.1% |
| Gradient boosting | 0.757 | 0.717 | 30.1% | 21.0% |
| Recency only (baseline) | 0.708 | 0.680 | 28.4% | 16.3% |
| Logistic regression, ranked by value at risk | n/a | n/a | 14.2% | **53.2%** |

![Churn model](results/figures/churn_model.png)

With half of the customers churning, a perfect list could reach at most 40% of churners in its top 20%. The model reaches 30%.

The more useful result for the business is the last row. Ranking by probability alone fills the call list with small, occasional buyers, who are the most likely to lapse. Multiplying by past spend puts the customers worth saving at the top: 53% of the spend held by customers who went on to churn sits in the top 20% of that list.

The strongest signals, from the standardised logistic-regression coefficients, are total past spend and number of orders (more of either means lower risk), and how overdue a customer is compared with their own usual gap between orders.

## How to run

```bash
pip install -r requirements.txt
python run_pipeline.py   # downloads the data, builds data/retail.db, runs everything (about 6 minutes)
pytest -q                # 7 tests on a small synthetic data set: cleaning rules, constraints, SQL logic, churn labels
```

## Repository structure

```
sql/              schema and the eight analysis queries
retail/
  data.py         download and stream the two-sheet workbook to CSV
  etl.py          cleaning rules, table building, SQLite load, query runner
  analytics.py    RFM segments, churn snapshots, models and campaign metrics
  plots.py        figures
run_pipeline.py   end-to-end study
results/          query outputs (CSV), churn metrics, summary.json, figures
docs/             technical report (PDF and Word)
tests/            pytest suite
```

## Limitations and next steps

- About 22% of clean lines have no customer ID, so customer-level results describe registered customers only.
- Past spend is a proxy for customer value. A margin-based lifetime-value model would rank customers better.
- The model ranks well, but its probabilities shift with the season. Calibrating per season, or adding a seasonal feature once more years of data exist, would fix that.
- Next steps: an uplift test of the retention campaign (who responds, not just who churns), and a weekly revenue forecast built on the same SQL layer.

Data: Daqing Chen, [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), UCI Machine Learning Repository, CC BY 4.0.

---

Nqobani Masayile · B.Eng. (Honors) Chemical Engineering · M.S. Information Systems Technology candidate, The George Washington University · [LinkedIn](https://www.linkedin.com/in/nqobani-masayile-264085345)
