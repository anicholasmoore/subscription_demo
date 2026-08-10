# Subscription Analytics Demo

This repository is an end-to-end subscription analytics project built from
deterministic synthetic data, DuckDB, and dbt. It models customer subscription
lifecycle, cancellation, tier movement, campaign attribution, and transaction
behavior through reporting-ready facts, dimensions, and marts.

![Subscription data model flow](subscription_demo_project/docs/assets/subscription-data-model-flow.svg)

## Quick Start

Use Python 3.10 or newer. From the repository root:

```powershell
python -m pip install -r requirements.txt
cd subscription_demo_project
python -m data_generator.pipeline
python load_raw_to_duckdb.py
cd sub_demo_dbt
dbt build --profiles-dir .
```

The generator outputs and DuckDB database are reproducible build artifacts and
are intentionally excluded from version control. The checked-in YAML files hold
the generation seeds and business rules.

## Project Guide

| Area | Purpose | Documentation |
| --- | --- | --- |
| Data generator | Creates customers, dimensions, experiments, lifecycle events, and transactions. | [Generator README](subscription_demo_project/data_generator/README.md) |
| Raw loader | Validates the generated CSV contracts and loads eight `_raw` tables into DuckDB. | [`load_raw_to_duckdb.py`](subscription_demo_project/load_raw_to_duckdb.py) |
| dbt project | Stages raw data, models lifecycle state, and publishes analytical facts, dimensions, and marts. | [dbt README](subscription_demo_project/sub_demo_dbt/README.md) |
| Architecture | Explains the full flow, layer boundaries, model lineage, and key design decisions. | [Architecture overview](subscription_demo_project/docs/architecture.md) |

## Models Worth Exploring

| Model | Why it matters |
| --- | --- |
| `int_subscription_state_intervals` | Turns paid-state events into bounded, non-overlapping intervals for point-in-time analysis. |
| `int_sub_cancel_track` | Links cancellation requests to reversals or completed cancellations without losing event grain. |
| `int_tier_change` | Separates the initiating tier-change event from its effective date, including renewal-effective downgrades. |
| `fct_transactions_enriched` | Publishes one row per transaction with product, subscription-state, discount, and normalized revenue context. |
| `mart_subscription_metrics` | Combines subscription stocks, flows, payments, transactions, and KPIs at reusable reporting periods. |

See the [architecture overview](subscription_demo_project/docs/architecture.md#core-model-spotlights)
for the model grains and downstream roles.

## Validation

The normal integrated check is:

```powershell
cd subscription_demo_project/sub_demo_dbt
dbt parse --profiles-dir .
dbt build --profiles-dir .
```

Generator-side validations run as part of `python -m data_generator.pipeline`.
The loader also supports a no-write contract check:

```powershell
cd subscription_demo_project
python load_raw_to_duckdb.py --dry-run
python -m unittest discover -s tests -p "test_*.py"
```

## License

This project is available under the [MIT License](LICENSE).
