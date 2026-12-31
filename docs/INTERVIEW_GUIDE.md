# Interview guide — Retention Intelligence

This is an **attributed portfolio extension of Koushik1708's MIT-declared project**. Review the implementation and explain your own contribution. Transactions are synthetic; do not claim client impact, production usage or measured retention uplift.

## 90-second answer

"Retail teams want to know which buyers return, which cohorts retain, and which previous buyers may stop purchasing. This project creates a reproducible analytics pipeline from synthetic e-commerce transactions. It validates relational data and quarantines invalid records, produces net sales, repeat purchase, RFM segments and first-purchase cohorts, and predicts no purchase within the subsequent 90 days. I improved the ML evaluation by using historical feature snapshots, selecting models and thresholds on earlier validation, and evaluating a later holdout. The full demo loaded 25,000 clean orders; selected logistic regression achieved 0.8413 ROC-AUC and 0.8926 PR-AUC on 3,602 test buyers. The dashboard connects insights to a ranked outreach list and a campaign economics simulator, but actual retention impact requires a randomised holdout experiment."

## CV grilling and technical concepts

| Interview question | Defensible answer |
|---|---|
| What is your business problem? | Prioritise limited retention outreach by understanding buying patterns and ranking existing buyers who may not return. Prediction does not establish treatment effect. |
| Why synthetic data? | Deterministic and reproducible without personal information. Generator assumptions influence performance, so results are not external validation. |
| What is the data grain? | Customers: customer ID; orders: order ID; items: order line ID; products: product ID. Features: one prior buyer per cutoff. Cohorts: first-purchase month and observed age. |
| Define churn. | Among previous completed buyers as of cutoff, label 1 if no completed order occurs in the following 90 days. Non-contractual churn is an operational proxy, not a definitive exit. |
| Why exclude never-buyers? | They need activation, not repeat purchase retention; separate the use cases. |
| How does ETL work? | Validate schemas, required fields, types, primary keys, dates, amounts, status, foreign keys, signup ordering and line reconciliation. Quarantine the first detected failure; raw = clean + rejected. |
| Why quarantine? | Preserve rejected rows for debugging rather than silently dropping them. Raw real customer payloads require restricted access. Only reason summaries are exported here. |
| Define RFM. | Recency = days since last completed purchase, frequency = completed orders, monetary = historical completed net sales. Rank-based scores preserve ties and segment customers. |
| What is monthly cohort retention? | Group on first completed purchase month. For each fully observed later month, count distinct retained buyers / original cohort size. Zero means observed but no activity; missing means unobserved or incomplete. |
| AOV? | Completed net sales / completed orders; don't average monthly AOVs without weights. |
| Repeat rate? | Buyers with >=2 completed orders divided by buyers with >=1; define time window. |
| CLV? | The project reports observed revenue per buyer and a trailing 12-month contribution proxy using assumed margin, not predictive discounted CLV. |
| Features? | Recency, tenure, purchase frequency, average order value, discounts, unsuccessful-order rate, recent/previous 90-day purchase activity, synthetic static acquisition and profile attributes. |
| Avoid leakage? | Features only use transactions at or before each cutoff; labels use strictly later 90-day outcomes. Training label windows finish before validation cutoff, validation finishes at test cutoff. Preprocessing trained only on training rows. |
| Do customers appear across windows? | Yes: temporal forecasting for returning buyers can include previous history from the same buyer. This is not an unseen-customer evaluation. Real status/profile data must be point-in-time. |
| Why logistic regression vs gradient boosting? | Logistic is a strong transparent baseline, scaled numeric and encoded category features. Boosting captures nonlinear interactions. Select by validation PR-AUC, not test. |
| Why PR-AUC? | Measures precision-recall trading off positive identification and outreach efficiency. Compare test prevalence. ROC-AUC measures ranking across thresholds; F1 depends on threshold. |
| What result can you defend? | Selected logistic achieved test PR-AUC 0.8926 vs simple recency 0.8819. It was selected before seeing final test scores. Recency is strongest predictive feature, not a causal driver. |
| Top-decile lift? | Precision among top 10% risk scores divided by prevalence, about 1.70x here. It is ranking lift, not incremental campaign lift. |
| Why threshold 0.35? | F1 was maximised on validation. Production should choose based on business utility, contact capacity and calibration. |
| Brier score? | Average squared prediction error between probabilities and binary outcomes. Lower is better; it alone doesn't certify calibration. |
| How would you productionise? | Secure point-in-time data, versioned features/models, incremental ingestion, real prospective evaluation, drift and calibration monitoring, campaign randomisation, and access controls. |

## Worked product case: repeat-purchase decline

Suppose repeat purchase falls from 30% to 24% for mature cohorts (illustrative). That's a 6 percentage-point or 20% relative decline. Confirm age-aligned cohorts, tracking, completed status, denominators and observation windows. Segment by acquisition, region, tier, first category and date. Test whether acquisition mix, price, fulfilment, seasonality or service explains the trend. Validate leading hypotheses against order and feedback evidence, propose a pilot, and measure incremental repeat purchase vs control with margin, complaint and opt-out guardrails.

## Worked guesstimate: campaign economics

Assume contact capacity 1,000, absolute incremental conversion 5 percentage points versus control, contribution per incremental order $30, contact cost $1. Incremental orders = 50, contribution $1,500, cost $1,000, net $500, break-even uplift 3.33 percentage points. These are hypothetical assumptions. Not all high-risk customers respond; use randomised groups and intention-to-treat analysis.

## SQL interview questions

1. RFM by customer: filter completed orders, aggregate distinct orders, last order and summed net sales; score with rank windows.
2. Monthly cohort: first purchase CTE, cohort size, grid of observed age months, left join distinct active customers; future cells excluded.
3. Sales and AOV: monthly completed net sales / unique completed orders, handle division by zero; compare with LAG.
4. Why not sum order amount after joining order items? A multi-item order duplicates the order fact. Aggregate items to order grain first.
5. ETL checks: validate joins, sum line totals at order grain and reconcile raw/accepted/invalid counts.

Reference scripts are in sql/. The verified execution path is SQLite plus Python analytics, not production PostgreSQL.

## Four-minute demo

1. Show README and upstream attribution; define the 90-day prediction target.
2. Open ETL summary and explain the four quarantined rows.
3. Show cohort heatmap and RFM segment; point out observed zero vs future.
4. Explain the temporal split with exact test cutoff and validation model choice.
5. Show model comparison with recency baseline; discuss synthetic assumptions.
6. Select a campaign audience and use the economics simulator; explain how to test uplift.
7. Conclude with production limitations and next steps.

## Suggested CV bullets (verify personal contributions)

- Extended an attributed e-commerce analytics repository with relational quality checks, RFM/cohort analytics and temporal churn evaluation; validated 25,000 clean synthetic orders from 25,004 raw rows.
- Compared logistic regression and gradient boosting with recency baseline; selected logistic regression achieved 0.8413 ROC-AUC and 0.8926 PR-AUC on a 3,602-buyer synthetic temporal holdout.
- Added a Streamlit dashboard, risk audience exports and campaign scenario planning, with reproducible tests and transparent metric definitions.

Do not claim original upstream authorship, measured real customer impact, live deployment or a production model.
