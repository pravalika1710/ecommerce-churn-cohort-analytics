# Retention Intelligence — E-commerce Churn & Cohort Analytics

**From dirty transactions to a defensible retention strategy.**

An end-to-end data analytics and machine learning portfolio extension that joins relational e-commerce data, quarantines invalid records, measures repeat purchase and cohort retention, predicts 90-day purchase inactivity, and turns a ranked audience into a transparent campaign scenario.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB)](requirements.txt) [![Data](https://img.shields.io/badge/Data-synthetic-127F78)](src/generate_data.py) [![Tests](https://img.shields.io/badge/Tests-pytest-315c78)](tests/) [![License](https://img.shields.io/badge/License-MIT-lightgrey)](LICENSE)

> **Provenance:** Enhanced, attributed adaptation of [Koushik1708/ecommerce-churn-cohort-analytics](https://github.com/Koushik1708/ecommerce-churn-cohort-analytics), upstream commit 4a9cf48, whose README declares MIT. Original work is credited to the upstream author. The changes focus on rigorous metrics, temporal evaluation, decisions and reproducibility. All results below use **synthetic data**; they are not real customer, client, production or intervention outcomes.

![Reproduced retention analytics overview](docs/assets/retention_overview.png)

**[Offline portfolio report](docs/index.html) · [Interview guide](docs/INTERVIEW_GUIDE.md) · [Power BI guide](docs/powerbi_setup_guide.md) · [Run outputs](reports/)**

## Business problem

E-commerce teams have limited retention budgets. Which customers should they understand better, and how should they prioritise outreach without wasting offers? The project separates three questions:

1. **What happened?** Net sales, repeat purchase, inactive buyer rate, RFM and age-aligned cohorts.
2. **Who might not return?** Rank previous buyers by the probability of no completed purchase over the next 90 days.
3. **What might we do?** Explore capacity-constrained outreach and conservative campaign scenarios. Measure actual incremental impact using a randomised holdout.

## Verified demo results

Reproduced with seed 42, 4,000 synthetic registered customers and 25,000 generated clean orders. Local SQLite; Python 3.12. Observation end: 2026-06-29.

| Data quality and product metric | Result |
|---|---:|
| Raw order rows → accepted | 25,004 → 25,000 |
| Quarantined invalid records | 4 |
| Completed orders | 21,895 |
| Prior completed buyers | 3,629 |
| Completed-order net sales (synthetic USD units) | $3,541,042.57 |
| Weighted average order value | $161.73 |
| Observed repeat purchase rate | 85.67% |
| Inactive for trailing 90 days (observed) | 58.17% |
| Final temporal test buyers | 3,602 |
| Test no-purchase label prevalence | 58.61% |

### Model selection and temporal holdout

Model selection was made on **validation PR-AUC**, not final test scores. Logistic regression won with validation PR-AUC 0.8616 vs 0.8603; its F1 threshold 0.35 was selected on validation.

| Model (latest historical holdout) | ROC-AUC | PR-AUC | F1 | Precision | Recall | Brier |
|---|---:|---:|---:|---:|---:|---:|
| Recency ranking baseline | 0.8154 | 0.8819 | — | — | — | — |
| **Logistic regression (selected)** | **0.8413** | **0.8926** | **0.7914** | **0.6873** | **0.9327** | **0.1612** |
| HistGradientBoosting | 0.8416 | 0.8933 | 0.7971 | 0.7208 | 0.8915 | 0.1595 |

Selected model top-10% precision: **99.45%**, ranking lift **1.70×** relative to 58.61% test prevalence. The synthetic generator embeds cadence patterns, so these results are only a demonstration. The already-strong recency baseline and modest PR-AUC improvement are transparently reported. Recency is the leading predictive feature, not a causal driver.

## Architecture

~~~mermaid
flowchart TD
  A["Synthetic customer / order / item / product CSVs"] --> B["ETL: schema + types + IDs + date / FK / line reconciliation"]
  B -->|Invalid| Q["Quarantine reason counts"]
  B -->|Valid| D["SQLite analytical warehouse"]
  D --> E["Metric layer: RFM, sales, cohorts, repeat / inactive buyers"]
  D --> F["Point-in-time feature snapshots"]
  F --> G["Train → validation → latest holdout"]
  G --> H["Locked model and current risk ranking"]
  E --> I["Streamlit dashboard + CSV / HTML report"]
  H --> I
  Q --> I
  I --> J["Campaign scenario / experiment design"]
~~~

The local runner is tested on SQLite. PostgreSQL DDL and analytical SQL are supplied as reference implementations; production migration and PostgreSQL integration tests are separate future work. Do not run the replace-table demo ETL on a production database.

## Quick start

~~~bash
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m src.run_demo
python -m src.render_report
python -m pytest -q
streamlit run dashboard/app.py
~~~

Open the URL displayed by Streamlit (usually http://localhost:8501). The dashboard reads checked-in demo exports, so it can launch immediately after installing dependencies. The runner regenerates all reports.

Custom synthetic run:

~~~bash
python -m src.run_demo --customers 8000 --orders 50000 --seed 42 --output reports
~~~

Results change with scale, seed and dependency versions. Regenerate the HTML report with python -m src.render_report. Docker:

~~~bash
docker build -t retention-intelligence .
docker run --rm -p 8501:8501 retention-intelligence
~~~

## Verification

Five automated tests passed locally, including full pipeline, ETL reconciliation, point-in-time features, KPI grain, and observed cohort zero vs unobserved period. All five Streamlit pages were smoke-tested with AppTest. PostgreSQL and the Docker image were not executed here. See [tests/](tests/).

## Explore the dashboard

| Page | Decision enabled |
|---|---|
| Executive overview | Track sales, completed orders, weighted AOV, repeat purchase and RFM mix. |
| Cohort retention | Compare first-purchase cohorts at equivalent ages. Observed empty months are zero; future/incomplete months are blank. |
| Customer risk & actions | Filter by geography/risk, choose campaign capacity, export candidates, estimate hypothetical economics. |
| Model evaluation | Compare ROC/PR-AUC, threshold metrics, Brier, ranking lift, curves and permutation importance. |
| Data quality | Reconcile raw / clean / rejected rows and inspect reason counts. |

## Methodology & metric dictionary

- **Net sales:** sum of completed order amounts after discounts. Excludes returned/cancelled attempts, not audited accounting revenue.
- **AOV:** completed net sales / unique completed orders.
- **Repeat purchase:** buyers with at least two completed orders / buyers with at least one.
- **RFM:** days since last completed purchase, completed order count and historical net sales; rank-based scores preserve ties.
- **Cohort retention:** unique active buyers in month N / original first-purchase cohort size; fully observed months only.
- **Observed inactivity:** historical buyers with at least 90 days since last purchase / historical buyers.
- **Predicted churn label:** no completed purchase within 90 days strictly after cutoff, among prior completed buyers. This proxy differs from observed inactivity.
- **CLV:** observed lifetime sales per buyer and trailing 12-month contribution-per-buyer proxy using assumed 30% margin. Not predictive CLV.

### Point-in-time modelling

Ordered label windows: train uses three historical cutoff snapshots (8,015 feature rows); validation uses a later 3,534-buyer snapshot; final test cutoff is 2026-03-31 (3,602 buyers). Features never use transactions after their cutoff. Current scoring is at 2026-06-29; future outcomes unknown.

Preprocessing fits only on training snapshots. Model and threshold are selected on validation and evaluated on test. Real deployment needs versioned point-in-time profiles and order-status history, real data, drift/calibration monitoring and treatment-effect experiments.

### Campaign decision simulation

Illustrative 1,000 contacts, +5 percentage-point incremental purchase probability vs control, $30 contribution/incremental order, $1/contact:

- Incremental orders: 50.
- Incremental contribution $1,500; cost $1,000.
- Scenario net $500; break-even uplift 3.33 percentage points.

These are assumptions, not measured outcomes. Risk ranking does not establish response to treatment.

## Output catalogue

| File | Contents |
|---|---|
| [metrics.json](reports/metrics.json) | Model and business metrics, baseline, assumptions |
| [etl_summary.json](reports/etl_summary.json) | Per-table reconciliation |
| [quarantine_summary.csv](reports/quarantine_summary.csv) | Reason counts (no raw rejected payloads committed) |
| [monthly_kpis.csv](reports/monthly_kpis.csv) | Monthly sales, counts, AOV, ARPU, growth |
| [cohort_retention.csv](reports/cohort_retention.csv) | Observed cohort-age rows |
| [rfm_segments.csv](reports/rfm_segments.csv) | Segment summaries |
| [customer_risk.csv](reports/customer_risk.csv) | Synthetic current scores, segment, priority |
| [risk_summary.csv](reports/risk_summary.csv) | Risk bands |
| [temporal_splits.csv](reports/temporal_splits.csv) | Model snapshots and rows |
| [model_curves.csv](reports/model_curves.csv) | ROC/PR points |
| [feature_importance.csv](reports/feature_importance.csv) | Permutation importance on holdout |

## Repository structure

~~~text
src/                  synthetic generator, ETL, metrics, temporal modelling, report runner
sql/                  PostgreSQL schema and analytical SQL reference
dashboard/app.py      interactive Streamlit retention dashboard
reports/              reproducible demo metrics and CSVs
docs/                 static visual report, interview guide, Power BI setup
tests/                ETL, boundaries, cohorts, full-pipeline tests
.github/workflows/    test workflow
Dockerfile            local dashboard container
~~~

## Improvements over upstream

- Temporal train/validation/test snapshots replace single-cutoff random split and test-selected model.
- Quarantine covers all four tables, item reconciliation, invalid keys.
- Age-aligned retention includes observed zeros without converting future months to false churn.
- Metric definitions distinguish registered customers, completed buyers, net sales and 90-day inactivity.
- Added recency ranking baseline, PR-AUC, Brier, top-decile lift, locked threshold, risk export and simulator.
- Offline visual report, dashboard, one-command runner, CI workflow, tests and interview guide.
- Original credit retained.

## Limitations & next steps

Synthetic generation is not external validation; repeated buyers across snapshots reflect longitudinal usage, not unseen-customer testing. Order status is assumed known by order date and static profiles are assumed available historically. Probability scores are not externally calibrated. PostgreSQL scripts have not been executed here; no actual Power BI PBIX or production deployment is claimed. Next: authorised real data, event-time versioning, external calibration, controlled experiments and secure incremental ingestion.

## Attribution & license

Original: [Koushik1708/ecommerce-churn-cohort-analytics](https://github.com/Koushik1708/ecommerce-churn-cohort-analytics) (upstream README declares MIT). This extension retains attribution and documents its own improvements. See [LICENSE](LICENSE). Review [INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md) before explaining the project in interviews.
