# Subscription Analytics Architecture

This project is a reproducible synthetic subscription analytics stack. Python
creates source-like CSV assets, a small loader publishes them as raw DuckDB
tables, and dbt turns those tables into lifecycle-aware facts, dimensions, and
reporting marts.

![Subscription data model flow](assets/subscription-data-model-flow.svg)

The diagram's editable source is
[`subscription-data-model-flow.mmd`](assets/subscription-data-model-flow.mmd).

## Pipeline at a glance

| Stage | Main assets | Contract |
| --- | --- | --- |
| Python generators | `data_generator/*` | Deterministic, YAML-configured synthetic dimensions, customers, experiments, subscription events, and transactions. |
| Raw source assets | `data/*.csv` | Portable files that preserve the generator outputs before warehouse typing. |
| DuckDB | `sub_demo_db.duckdb` | Eight source relations in `main`, each named `*_raw`. |
| dbt staging | `stg_sub_demo__*` | Typed and normalized one-to-one source views. |
| Lifecycle and state transformations | `int_*` | Event pairing, state reconstruction, effective ranges, transaction context, and reusable aggregates. |
| Canonical facts and dimensions | `dim_*`, `fct_*` | Stable consumer-facing row-level interfaces. |
| Reporting marts | `mart_*` | Overall, tier, campaign, and experiment outputs at declared grains. |

## 1. Python generators

`data_generator.pipeline` runs five modules in dependency order:

1. `dimensions.dim_generator` creates the date, campaign, product, and
   date-versioned subscription-plan references.
2. `shared.customer_gen` creates customer profiles and account status.
3. `testing.testing_generator` creates experiment assignments and outcomes.
4. `shared.subscriber_gen` creates subscription lifecycle events.
5. `transactions.transaction_gen` creates organic purchases and mirrored
   subscription charges.

Configuration lives beside each module in YAML. The generators validate keys,
windows, lifecycle sequencing, payment math, target counts, and cross-file
references as part of generation. They write the following source assets to
`data/`:

| CSV | Meaning |
| --- | --- |
| `dim_dates.csv` | Reporting calendar. |
| `dim_campaign.csv` | Campaign definitions and active windows. |
| `dim_product.csv` | Product catalog and prices. |
| `dim_subscription.csv` | Date-versioned subscription plans. |
| `customers.csv` | Customer profiles. |
| `experiment_log.csv` | Experiment assignment, exposure, and adoption events. |
| `subscriber_events.csv` | Subscription lifecycle event stream. |
| `transactions.csv` | Organic and subscription transactions. |

`subscriber_event_run_summary.csv` and `transaction_run_summary.csv` are
generation diagnostics, not dbt sources.

## 2. Raw assets and DuckDB

`load_raw_to_duckdb.py` is the explicit boundary between files and warehouse
relations. It validates every file, header, and value cast, then atomically
replaces the selected raw tables. It maps the eight analytical CSVs to the raw
tables declared in `sub_demo_dbt/models/sources.yml`:

| CSV | DuckDB relation |
| --- | --- |
| `customers.csv` | `main.customers_raw` |
| `dim_campaign.csv` | `main.dim_campaign_raw` |
| `dim_dates.csv` | `main.dim_dates_raw` |
| `dim_product.csv` | `main.dim_product_raw` |
| `dim_subscription.csv` | `main.dim_subscription_raw` |
| `experiment_log.csv` | `main.experiment_log_raw` |
| `subscriber_events.csv` | `main.subscriber_events_raw` |
| `transactions.csv` | `main.transactions_raw` |

The default development profile reads `sub_demo_db.duckdb` from the project
root. Keeping loading outside dbt makes the source boundary visible: generators
own file creation, the loader owns raw relations, and dbt owns analytical
transformation.

Use `python load_raw_to_duckdb.py --dry-run` to validate all eight inputs without
touching DuckDB. `--data-dir`, `--database`, and `--only` support alternate
locations and focused reloads while preserving the default path contract.

## 3. dbt staging

Each `stg_sub_demo__*` view selects from exactly one declared raw source. Staging
normalizes names and types, casts timestamps to timezone-aware values, derives
business dates in `America/Chicago`, and exposes small source-level quality
flags. It does not reconstruct lifecycle state.

The key staging streams are:

- `stg_sub_demo__subscriber_events` for state, cancellation, tier, and campaign
  logic.
- `stg_sub_demo__transactions` for the transaction fact.
- `stg_sub_demo__dim_subscription` for date-effective plan context.
- `stg_sub_demo__dim_campaign` for campaign validity and descriptive labels.
- `stg_sub_demo__dim_dates` for reporting periods and completeness.

Staging models are views so the raw-to-normalized contract stays inspectable.

## 4. Lifecycle and state transformations

The subscription branch is built in deliberate steps:

```text
stg_sub_demo__subscriber_events
  +-> int_sub_state -> int_sub_campaign_tracker
  +-> int_sub_cancel_track
  `-> int_tier_change

int_sub_state + campaign tracker + cancel track + tier change
  -> int_base_sub_model
  -> int_subscription_state_intervals

state intervals + cancel track + tier change
  -> int_subscription_lifecycle_context

staged transactions + products + plans + state intervals
  -> int_transactions_processed

state intervals + base state + lifecycle context + reporting dates
  -> daily and period metrics
```

- `int_sub_state` keeps the paid-state events: Subscribe, Renew, Resubscribe,
  and Upgrade.
- `int_sub_campaign_tracker` adds Actual, Last Touch, and Acquisition campaign
  perspectives at state-event grain.
- `int_sub_cancel_track` pairs cancellation requests with reversals or completed
  cancellations.
- `int_tier_change` resolves immediate upgrades and renewal-effective
  downgrades.
- `int_base_sub_model` is the canonical paid-state interface, including payment,
  campaign, cancellation, and tier-movement context.
- `int_subscription_state_intervals` turns those state rows into effective
  timestamp ranges.
- `int_subscription_lifecycle_context` publishes cancellation and tier events
  with the state, plan, and campaign context in effect.
- `int_transactions_processed` uses the effective ranges to attach active
  subscription context to each transaction.

The remaining intermediate models create reusable daily subscription stock and
flow measures, opening-cohort cancellations, and five-grain transaction
aggregates for the marts.

## 5. Canonical facts and dimensions

The core folder is the public row-level interface:

| Model | Grain | Built from |
| --- | --- | --- |
| `dim_dates` | Calendar date | `int_dates` |
| `dim_customers` | Customer | Customer staging |
| `dim_campaigns` | Campaign UUID | Campaign staging |
| `dim_subscriptions` | Subscription version | Subscription staging |
| `fct_subscription_model` | Paid subscription-state event | `int_base_sub_model` |
| `fct_subscription_lifecycle` | Cancellation or tier-movement event | `int_subscription_lifecycle_context` |
| `fct_transactions_enriched` | Source transaction | `int_transactions_processed` |

Plan identity is not only `subscription_id`: the subscription dimension is
date-versioned, so facts expose `subscription_version_id` where a durable
date-effective join key is needed. Product attributes are intentionally
denormalized into `fct_transactions_enriched`; there is no separate public
product dimension in the current contract.

## 6. Reporting marts

The mart layer serves four reporting views of the system:

- `mart_subscription_metrics` has one row per `time_grain` and
  `period_start_date`.
- `mart_subscription_metrics_by_tier` adds `subscription_id` and
  `program_type`, including the not-subscribed population where appropriate.
- `mart_subscription_metrics_by_campaign` adds campaign perspective and UUID;
  every period can be read through Actual, Last Touch, or Acquisition context.
- `mart_experiment_outcomes` has one descriptive funnel per experiment and arm.
  It summarizes assignment, exposure, and adoption; it is not a causal-lift
  model.

Subscription marts support daily, weekly, monthly, quarterly, and annual
periods. They combine subscriber stock, in-period flows, payments, tier moves,
cancellation activity, transactions, and derived KPIs. `is_complete_period`
allows consumers to distinguish closed periods from partial current periods.

## Core model spotlights

### `int_subscription_state_intervals`

**Grain:** one row per canonical subscription-state event.

The model sequences a customer's state events and creates half-open ranges,
`[state_start_at, state_end_at)`. The end is the earlier of the next state and a
matched cancellation boundary. Open states use an infinite timestamp internally
and expose a null `state_end_date_exclusive`. This is the shared point-in-time
join contract for transactions, daily stock, and lifecycle attribution.

### `int_sub_cancel_track`

**Grain:** one row per cancellation request, reversal, or cancellation event.

Requests and outcomes are paired within the same subscriber/customer stream and
renewal boundary, with the request preceding the outcome.
`cancellation_request_event_id` connects the request and outcome. `cancel_at`
appears on both rows of a completed cancellation pair but remains null for a
reversal, and only the completed cancellation row is marked as having a matching
request. That distinction separates cancellation intent, saved cancellations,
and churn.

### `int_tier_change`

**Grain:** one row per initiating Upgrade or Downgrade event.

An upgrade is effective immediately. A downgrade remains pending until the
matching Renew event, so the row preserves the initiating event, effective
event, from/to plans, and both dates. Date-effective subscription joins ensure a
plan ID with multiple versions receives the correct program context.

### `fct_transactions_enriched`

**Grain:** one row per raw transaction.

This fact combines product attributes, source financial fields, separated USD
and gem measures, and explicit discount eligibility/application flags. A
half-open interval join answers whether the customer was actively subscribed at
`ordered_at`; a second date-effective join assigns the exact subscription
version. Subscription charges also retain their originating state-event key.

### `mart_subscription_metrics`

**Grain:** one row per reporting grain and period start.

This mart rolls daily state into beginning, ending, and average subscriber stock;
adds subscriptions, renewals, resubscriptions, tier changes, cancellation
activity, and payments; joins transaction measures; and computes KPIs. Churn is
based on completed cancellations from the cohort active at the beginning of the
period, keeping its numerator aligned with the denominator.

## Quality and reconciliation

Quality checks are distributed by layer:

- staging generic tests enforce source-derived keys, accepted domains,
  nullability, and relationships;
- intermediate singular tests enforce lifecycle pairing, state interval bounds,
  effective tier changes, and persisted validation severity;
- fact tests enforce source-key parity, subscription-charge linkage,
  point-in-time state joins, and financial projections;
- mart tests enforce declared grains, period domains, KPI formulas, and additive
  reconciliation from tier and campaign views back to the overall mart.

`int_subscription_logic_validation` is retained as queryable QA infrastructure.
Its stable violation codes are routed through separate warning and error tests.

## Reproduce the stack

Run from `subscription_demo_project`:

```text
python -m pip install -r ../requirements.txt
python -m data_generator.pipeline
python load_raw_to_duckdb.py --dry-run
python load_raw_to_duckdb.py
cd sub_demo_dbt
dbt parse --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

For a fast generator check, use
`python -m data_generator.pipeline --skip-transactions`. For a single ordered
dbt command, replace the parse/run/test sequence with
`dbt build --profiles-dir .`.

See [`data_generator/README.md`](../data_generator/README.md) for generator
configuration and [`sub_demo_dbt/README.md`](../sub_demo_dbt/README.md) for dbt
development commands and consumer entry points.
