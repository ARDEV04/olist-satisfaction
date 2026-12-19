# Olist: why do customers leave bad reviews?

[![ci](https://github.com/ARDEV04/olist-satisfaction/actions/workflows/ci.yml/badge.svg)](https://github.com/ARDEV04/olist-satisfaction/actions/workflows/ci.yml)

An end-to-end analysis of the public Olist Brazilian e-commerce data (99,441 orders, 8 tables,
Sep 2016 to Oct 2018): a typed SQLite warehouse, six analytical SQL files, a statistical layer,
five charts and an interactive Streamlit dashboard.

**Question:** what drives 1-2 star reviews, and what would a marketplace operator change first?

## Contents

[Summary](#summary) · [Findings](#findings) · [Recommendations](#what-i-would-do-estimates-not-promises) ·
[Data and model](#data-and-model) · [Method](#method) · [Dashboard](#dashboard) · [Data quality](#data-quality) ·
[Limitations](#limitations-read-these-before-quoting-a-number) · [Run it](#run-it) · [Tests and CI](#tests-and-ci) ·
[Layout](#layout) · [FAQ](#faq) · [Data and license](#data-and-license)

## Summary

Olist is a Brazilian marketplace that connects small sellers to customers. This project asks one business question,
**what drives bad reviews, and what should the operator change first?**, and answers it end to end: load and
validate the raw data, model it in SQL, test the hypotheses statistically, size the options, and present the result
in a dashboard. The short answer: late delivery is the single biggest controllable driver, it behaves like a
cliff rather than a slope, it is concentrated by region and season rather than by a few bad sellers, and the
cheapest first lever is the promised delivery date, not seller policing.

## Findings

| | |
|---|---|
| Late deliveries | **8.0%** of 95,824 analysed orders |
| Average score, on time vs late | **4.29 vs 2.57** (difference 1.73, bootstrap 95% CI 1.69 to 1.77) |
| 1-2 star reviews, on time vs late | **9.2% vs 54.1%** |
| Late orders' share of all 1-2 star reviews | **34%** (from 8% of orders) |
| Odds of a 1-2 star review when late | **12.3x** (95% CI 11.7 to 12.9), after controlling for item value, freight share, basket size, sellers, instalments and state |

![Delay vs score](reports/figures/delay_vs_score.png)

1. **Lateness is a cliff, not a slope.** Average score is 4.13 on time, 3.77 up to 3 days late, 2.32 at 3-7 days
   and about 1.7 beyond a week. Odds ratios for a bad review: 2.5x, 17x and 38x.
2. **Promises are heavily padded, yet lateness is concentrated.** 92% of orders arrive before the promised
   date (median 12 days early). Three months (2017-11, 2018-02, 2018-03) hold 22% of orders but 46% of late ones.
3. **It is regional and seasonal more than a seller problem.** Late rates reach 23% in AL, 19% in MA and 13% in RJ,
   against 5.8% in SP. The worst 10% of sellers (62 of 623 with 30+ orders) handle 6% of orders and cause only
   14% of late ones.
4. **Retention is the other half of the story.** Only 3.0% of customers ever order twice, and 22% of customers
   (lapsed, high value) account for 40% of revenue.

![State late rate](reports/figures/state_late_rate.png)


### Satisfaction by delivery delay

| Delivered relative to the promised date | Orders | Share | Avg score | 1-2 star rate |
|---|---:|---:|---:|---:|
| 10+ days early | 56,905 | 59.4% | 4.32 | 9.0% |
| 3-10 days early | 26,553 | 27.7% | 4.26 | 9.5% |
| On time (up to 3 days early) | 4,705 | 4.9% | 4.13 | 11.2% |
| 0-3 days late | 2,636 | 2.8% | 3.77 | 19.1% |
| 3-7 days late | 1,773 | 1.9% | 2.32 | 61.3% |
| 7-14 days late | 1,748 | 1.8% | 1.74 | 78.2% |

Arriving early barely helps (4.32 vs 4.13); arriving late hurts a lot. Being up to three days late costs about
0.4 points, but past three days the score collapses. A late order is also the strongest term in the logistic model.

### Odds of a 1-2 star review (logistic regression, n = 95,823, pseudo R-squared 0.148)

| Lateness vs on time | Odds ratio | 95% CI |
|---|---:|---|
| Any lateness | 12.3 | 11.7 to 12.9 |
| 0-3 days late | 2.5 | 2.3 to 2.8 |
| 3-7 days late | 17.1 | 15.4 to 18.9 |
| 7+ days late | 38.0 | 34.7 to 41.5 |

Controls: log item value, freight share of price, items in basket, multiple sellers, instalments and customer state.

### Customer value (RFM)

| Segment | Customers | Share of customers | Share of revenue |
|---|---:|---:|---:|
| Lapsed, high value | 21,051 | 22.2% | 40.1% |
| Recent, high value | 14,649 | 15.4% | 28.2% |
| Lapsed, lower value | 34,295 | 36.1% | 15.8% |
| Recent, lower value | 22,107 | 23.3% | 10.3% |
| Repeat buyers | 2,888 | 3.0% | 5.7% |

Almost every customer buys once, so frequency barely varies and the segmentation leans on recency and spend. A
scenario in which 1% of lapsed high-value customers place one more order adds roughly R$63K (0.4% of revenue),
which shows that win-back alone is a small lever.

## What I would do (estimates, not promises)

| Lever | Late orders avoided | Upper bound on effect |
|---|---|---|
| Recalibrate promised dates in 14 slow states (about 5.5 extra days on average, biggest in RJ, BA, CE, MA, ES) | 1,383 (**18%** of late orders) | up to +0.025 average score, about 620 fewer unhappy reviews |
| Bring the worst-decile sellers to the median seller's late rate | 595 (**8%**) | up to +0.011 average score, about 270 fewer unhappy reviews |

The regional lever is more than twice as large as the seller lever, so I would start there. Both numbers are
**upper bounds**: they assume the late-vs-on-time gap is causal and, for the promise lever, that a longer promise
does not reduce conversion. That is untested here and is exactly what an A/B test of promised dates should measure.

## Data and model

Eight Olist tables are loaded into a typed SQLite database (`sql/00_schema.sql`) with primary and foreign keys:

| Table | Rows | Grain |
|---|---:|---|
| customers | 99,441 | one row per order-time customer id (`customer_unique_id` identifies the person) |
| orders | 99,441 | one row per order, with purchase, approval, carrier, delivery and promised timestamps |
| order_items | 112,650 | one row per item in an order |
| order_payments | 103,886 | one row per payment instalment record |
| order_reviews | 99,224 | one row per review (an order can have several) |
| products / sellers / category_translation | 32,951 / 3,095 / 71 | dimensions |

`sql/01_order_facts.sql` then builds `order_facts`, **one row per order**, which most analyses read. Its rules are
explicit because they change the results:

- an order with several reviews keeps the **latest** one by answer time;
- the **primary item** is the most expensive one (ties: lowest item number), and category and primary seller come from it;
- `delay_days = delivered - promised`, so a positive value means late;
- `analyzable = 1` means delivered, with a recorded delivery date and a review (95,824 orders).

## Method

| Question | Technique | Where |
|---|---|---|
| Is lateness associated with lower scores? | Difference in mean scores with a **bootstrap CI** (multinomial resampling over the five score counts, fixed seed), **Mann-Whitney U** and rank-biserial effect size (P(on-time scores higher) = 0.78) | `stats.compare_scores` |
| How much of the unhappiness is lateness? | Share of 1-2 star reviews that are late vs share of orders that are late | `stats.late_share_of_unhappy` |
| Is it still true after controls? | **Logistic regression** (statsmodels) with odds ratios and a delay dose-response | `stats.low_review_model` |
| Where and when does it happen? | State summary, category x state hotspots, monthly trend, peak-month concentration | `sql/04`, `sql/07`, `stats.peak_lateness` |
| Is it a seller problem? | Seller scorecard with deciles (`NTILE`), concentration of late orders, Pareto cumulative share | `sql/03`, `stats.seller_concentration` |
| Do customers come back? | Monthly acquisition cohorts, retention by months since first purchase | `sql/05` |
| Who is worth winning back? | RFM segments (`NTILE` on recency and spend) | `sql/06` |
| What would a fix be worth? | Counterfactual scenarios, clearly labelled as upper bounds | `stats.promise_recalibration`, `stats.counterfactual_uplift` |

SQL features used: CTEs, `ROW_NUMBER`, `RANK`, `NTILE`, `LAG`, framed moving averages, cumulative sums.
Charts are written so the title states the finding, and every figure is regenerated by the pipeline.

![Monthly trend](reports/figures/monthly_trend.png)

![Seller distribution](reports/figures/seller_late_distribution.png)

![Cohort retention](reports/figures/cohort_retention.png)

## Dashboard

`streamlit run app/streamlit_app.py` opens five tabs. It reads only the small files in `reports/`, so it works
without the raw dataset.

| Tab | What you can do |
|---|---|
| Overview | headline KPIs, monthly late rate against average score, peak-month concentration |
| Delivery vs satisfaction | score and bad-review rate by delay bucket, adjusted odds ratios |
| Where it happens | late rate by state, the promise-recalibration estimate by state, category x state hotspot table with filters |
| Sellers | concentration of late orders, scatter of late rate against score, filterable scorecard |
| Customers | RFM segments, cohort retention heatmap, win-back scenario |

To publish it, deploy the repo on Streamlit Community Cloud with the main file set to `app/streamlit_app.py`.

## Data quality

The loader refuses to run if row counts differ from the official release, keys are duplicated, scores fall outside
1-5, timestamps do not parse or money is negative. Known quirks are **counted and reported, not silently fixed**
(`reports/data_quality.json`):

| Check | Count |
|---|---:|
| Orders delivered per status field but without a delivery date | 8 |
| Orders with a delivery date but not marked delivered | 6 |
| Carrier pickup recorded before purchase | 161 |
| Orders without items | 775 |
| Orders without a review | 768 |
| Orders with more than one review (latest kept) | 547 |
| Products without a category | 623 |
| Broken foreign keys (all tables) | 0 |

## Limitations (read these before quoting a number)

- **Observational, self-selected reviews.** Only reviewers are analysed; 768 orders have no review and
  undelivered orders are excluded. The odds ratio is an association after adjustment, not a causal effect: late
  orders also differ by region and season in ways the controls only partly capture.
- **Estimates are scenarios.** The levers rest on stated assumptions and carry no confidence interval.
- **Modelling choices matter.** Orders with several reviews keep the latest; the "primary" item (for category
  and seller) is the most expensive one; delay is measured against the date promised at purchase.
- **Cohort data is short.** Retention for late cohorts has a shorter observation window.
- **Known quirks are reported, not fixed** (`reports/data_quality.json`): 161 orders picked up by the carrier
  before purchase, 547 orders with multiple reviews, 789 reused review ids, 775 orders without items, 623
  products without a category.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# 1. get the data (see data/README.md), then
python -m olist.pipeline all        # builds data/olist.db, runs SQL + stats, writes reports/ (~20 s)

# 2. explore
streamlit run app/streamlit_app.py  # reads the committed snapshot; raw data not needed

# 3. check
pytest -q && ruff check .
```

## Tests and CI

`pytest` runs 30 tests against a small synthetic dataset with a known answer (late orders are built to score about
1.5 against 4.5): loader validation errors, the `order_facts` rules (latest review wins, primary item, undelivered
orders excluded), every SQL file, bootstrap determinism and the statistics functions. GitHub Actions runs `ruff`,
`pytest` on Python 3.11 to 3.13, and renders the dashboard from the committed snapshot.

### Browser tests (Selenium)

`ui_tests/` drives the real dashboard in headless Chrome with Selenium and pytest: 23 tests in a page-object structure
(`pages/dashboard.py` holds every selector and wait, `test_dashboard_ui.py` reads like user stories).

```bash
pip install -r requirements-ui.txt
pytest ui_tests            # starts the Streamlit app on a free port itself, about a minute
UI_BASE_URL=https://your-deployed-app pytest ui_tests   # same tests against a deployed copy
```

What they check: page title and heading; the four KPI cards against `reports/snapshot/kpis.csv`; the five tabs in order;
that every tab renders a chart or table with no Streamlit error box; that the numbers quoted in the text (late versus
on-time score, adjusted odds ratio and its confidence interval, the promise-recalibration estimate) equal `results.json`
and that the "association, not causation" caveat stays next to the odds ratio; the sellers filters (the minimum-orders
slider at four positions and the state multiselect combined with the slider) against counts computed from the CSV with
pandas; the slider at its extremes; no severe browser console errors; and no horizontal overflow at phone width (390 px).
Expected values are computed from the snapshot, so the tests fail when the page disagrees with the data and not when the
data is legitimately refreshed. A screenshot is saved to `ui_tests/artifacts/` for every failing test, and CI uploads it.

Checked for usefulness with six deliberate bugs in the app (an off-by-one in the slider filter, a wrong KPI value, the
causation caveat removed, a crash in one tab, an inverted state filter, a renamed tab): each was caught by at least one
test. Limitation: Streamlit draws data tables on a canvas, so the tests assert that a table renders but cannot read its
cell values from the page.

## Layout

```
sql/        00 schema, 01 order_facts (one row per order), 02-07 analyses
src/olist/  db.py (strict loader + quality report), queries.py, stats.py, figures.py, pipeline.py (CLI)
app/        Streamlit dashboard
tests/      pytest on a small synthetic dataset with a known answer
ui_tests/   Selenium browser tests for the dashboard (page objects, fixtures, screenshots on failure)
reports/    results.json, data_quality.json, figures/, snapshot/ (CSV inputs for the dashboard)
```

SQL techniques: CTEs, `ROW_NUMBER`/`RANK`/`NTILE`/`LAG`, framed moving averages, cumulative sums (Pareto),
cohort retention, RFM segmentation. Python: bootstrap CI by multinomial resampling, Mann-Whitney U with
rank-biserial effect size, logistic regression with odds ratios.

## FAQ

**Why is the delay measured against the promised date, not the delivery time?** Customers judge a delivery against
what they were told. The platform promises about 12 days earlier than it delivers on average, so raw delivery time
would mix in expectations that the data cannot observe.

**Why can late orders look 12x worse if the score gap is only 1.7 points?** Different measures: 12x is the odds of a
1-2 star review (a threshold outcome), and 1.7 is a difference in mean score. Both describe the same cliff.

**Does the dashboard need the raw data?** No. It reads the committed aggregates in `reports/`.

**Why are the raw CSVs not in the repo?** They are CC BY-NC-SA 4.0 and large. `data/README.md` shows how to download them.

**Can I trust the scenarios?** Treat them as sizing, not forecasts. They assume the late-vs-on-time gap is causal and
that longer promises do not reduce conversion. Test the second one with an A/B test before changing anything.

## Data and license

Code: MIT. Data: [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
CC BY-NC-SA 4.0, not redistributed here. The committed `reports/snapshot` files are aggregates derived from it.
