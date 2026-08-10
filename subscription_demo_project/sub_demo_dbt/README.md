# Subscription Analytics dbt Project

This dbt project turns generated subscription, transaction, campaign, customer,
product, and experiment data in DuckDB into tested analytics facts, dimensions,
and subscription marts.

For the full system design, start with the
[architecture overview](../docs/architecture.md).

## Quick start

From `subscription_demo_project`, install the small project dependency set,
generate the CSV assets, and load them into DuckDB:

```text
python -m pip install -r ../requirements.txt
python -m data_generator.pipeline
python load_raw_to_duckdb.py --dry-run
python load_raw_to_duckdb.py
```

Then run dbt from this directory:

```text
cd sub_demo_dbt
dbt parse --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

`profiles.yml` points the development target at
`../sub_demo_db.duckdb`. The loader must therefore run before dbt on a fresh
checkout. If the CSV files already exist, only the load and dbt commands are
needed. The dry run validates all files, headers, and value casts without
changing the database; the following load atomically replaces all eight raw
tables.

## Model layers

| Layer | Materialization | Purpose |
| --- | --- | --- |
| `models/staging` | Views | Rename, type, and normalize the eight `main.*_raw` source tables. |
| `models/intermediate` | Tables | Reconstruct subscription state, pair lifecycle events, create effective intervals, enrich transactions, and aggregate reusable measures. |
| `models/marts/core` | Views | Publish canonical facts and dimensions with stable consumer-facing names. |
| Other `models/marts` paths | Tables | Publish overall, tier, campaign, and experiment reporting outputs. |

The project uses `America/Chicago` as its business timezone. Timestamp-to-date
logic in staging and intermediate models reads that value from
`vars.business_timezone` in `dbt_project.yml`.

## Consumer-facing models

| Model | Grain | Use it for |
| --- | --- | --- |
| `dim_dates` | One row per calendar date | Reporting periods and completeness flags. |
| `dim_customers` | One row per customer | Customer profile and account attributes. |
| `dim_campaigns` | One row per campaign | Campaign definitions and validity windows. |
| `dim_subscriptions` | One row per subscription version | Date-effective plan and program attributes. |
| `fct_subscription_model` | One row per paid subscription-state event | Canonical subscription state, payment, campaign, and lifecycle flags. |
| `fct_subscription_lifecycle` | One row per cancellation or tier-movement event | Contextualized cancellation risk, completed churn, upgrades, and downgrades. |
| `fct_transactions_enriched` | One row per source transaction | Product, financial, discount, and active-subscription context. |
| `mart_subscription_metrics` | One row per time grain and period | Overall subscription and transaction KPIs. |
| `mart_subscription_metrics_by_tier` | One row per time grain, period, and tier | Plan and program performance. |
| `mart_subscription_metrics_by_campaign` | One row per time grain, period, campaign perspective, and campaign | Actual, Last Touch, and Acquisition reporting. |
| `mart_experiment_outcomes` | One row per experiment and arm | Descriptive assignment, exposure, and adoption funnels. |

`fct_subscription_model`, `fct_subscription_lifecycle`, and
`fct_transactions_enriched` are the preferred row-level interfaces. The
`int_*` models remain useful when developing or auditing lifecycle logic.

## Five models worth reading

### `int_subscription_state_intervals`

Converts canonical state events into non-overlapping half-open timestamp ranges:
`[state_start_at, state_end_at)`. A range ends at the next state or at the
completed-cancellation boundary, whichever comes first. These intervals make
point-in-time transaction and daily subscriber attribution explicit.

### `int_sub_cancel_track`

Keeps one row per cancellation request, reversal, or cancellation and links a
request to at most one outcome using subscriber, customer, ordering, and renewal
boundary rules. `cancellation_request_event_id` is the stable lifecycle key;
only a matched completed cancellation sets
`matching_preceding_cancellation_req` to true.

### `int_tier_change`

Keeps one row per initiating upgrade or downgrade. Upgrades are effective at
the initiating event. Downgrades become effective at their matched next renewal,
so the model retains both request-time and effective-time plan context. Plan
attributes are joined date-effectively.

### `fct_transactions_enriched`

Publishes every source transaction with product attributes, USD and gem
financial projections, discount eligibility/application flags, and the active
subscription interval at order time. The active subscription version is joined
date-effectively rather than by plan ID alone.

### `mart_subscription_metrics`

Rolls daily subscription stock and flows into daily, weekly, monthly, quarterly,
and annual periods. It combines beginning/end/average subscriber counts,
subscription movements and payments, opening-cohort cancellations, transaction
measures, and derived KPIs such as churn, ARPU, and transactions per purchaser.
`is_complete_period` distinguishes closed periods from partial ones.

## Development and validation

Run the whole project after changing shared lifecycle logic:

```text
dbt parse --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

Use `build` for one ordered command:

```text
dbt build --profiles-dir .
```

Useful focused checks include:

```text
dbt run --select +path:models/intermediate --profiles-dir .
dbt test --select path:models/intermediate --profiles-dir .
dbt build --select +int_subscription_state_intervals+ --profiles-dir .
dbt build --select +fct_transactions_enriched --profiles-dir .
dbt build --select +mart_subscription_metrics --profiles-dir .
```

The singular tests in `tests/` check more than uniqueness: they enforce event
pairing, interval boundaries, date-effective joins, fact parity, mart grains,
KPI formulas, and reconciliation between overall, tier, and campaign outputs.
`int_subscription_logic_validation` also persists event-level error and warning
findings for inspection.

To browse the compiled lineage and model catalog:

```text
dbt docs generate --profiles-dir .
dbt docs serve --profiles-dir .
```
