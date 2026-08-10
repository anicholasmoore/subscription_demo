# Data Generator Design

Last updated: 2026-08-09

## Purpose

`data_generator` builds a clean, deterministic source dataset for the subscription
demo. It creates customers, reference dimensions, experiment assignments,
subscriber lifecycle events, and transactions. dbt is intentionally outside this
boundary.

## Architecture

Generation runs in dependency order:

```text
dimensions/dim_generation.yml
  -> dimensions/dim_generator.py
  -> data/dim_dates.csv
  -> data/dim_campaign.csv
  -> data/dim_product.csv
  -> data/dim_subscription.csv

shared/customer_generation.yml
  -> shared/customer_gen.py
  -> data/customers.csv

testing/testing_generation.yml + data/customers.csv
  -> testing/testing_generator.py
  -> data/experiment_log.csv

shared/subscriber_events.yml
  + data/customers.csv
  + data/dim_campaign.csv
  + data/dim_subscription.csv
  + data/experiment_log.csv
  -> shared/subscriber_gen.py
  -> data/subscriber_events.csv
  -> data/subscriber_event_run_summary.csv

transactions/transaction_generation.yml
  + data/customers.csv
  + data/subscriber_events.csv
  + data/dim_product.csv
  + data/dim_subscription.csv
  -> transactions/transaction_gen.py
  -> data/transactions.csv
  -> data/transaction_run_summary.csv
```

`pipeline.py` is a thin orchestrator over those modules. It does not duplicate
generation logic.

## Refactor Decisions

The previous combined reference module had two responsibilities: dimension
reference data and experiment/testing data. It is now split into:

- `dimensions/dim_generator.py`
- `dimensions/dim_validation.py`
- `dimensions/dim_generation.yml`
- `testing/testing_generator.py`
- `testing/testing_validation.py`
- `testing/testing_generation.yml`

Customer and subscriber scripts live in `shared` because subscribers depend on
customers and both use the shared config loader. Transaction scripts live in
`transactions` because they have their own catalog, pricing, pattern, and
validation rules.

Imports now use package paths such as `data_generator.shared.config`. Executable
modules still include a small direct-script bootstrap so both direct file runs
and `python -m ...` work.

The dimension generator now uses `random.choices` for weighted config selection
instead of a hand-written cumulative-weight loop. Larger row-level generation
keeps `csv`, `dataclasses`, `Decimal`, and explicit loops because those rules are
business-stateful and easier to read than equivalent dataframe code.

## Dependency Use

Generator dependencies are declared in the repository-level `requirements.txt`.

The code currently relies on:

- `PyYAML` for YAML config loading.
- `tzdata` indirectly for reliable `zoneinfo` behavior on Windows.
- Python standard-library modules for CSV IO, UUIDs, dates, decimals, random
  sampling, subprocess orchestration, and validation helpers.

Dataframe, fake-data, and CLI helper libraries are intentionally absent: the
stateful lifecycle rules remain clearer with the standard library and the
small direct dependency set.

## Stable Contracts

Current hard constraints preserved by the generators:

- 100,000 customers.
- 30,000 ever-subscribed customers.
- 20,000 final active paid subscribers.
- 850 Dungeon Master experiment subscribed adopters.
- Dungeon Master final active share stays below the 10% cap.
- `subscription_id` remains the stable business tier identifier.
- `subscription_version_id` identifies dated availability rows.
- Generated reference dates use ISO `YYYY-MM-DD`.
- Subscriber payment fields are `gross_payment_amt`, `discount_amt`, and `net_payment_amt`.

## Validation Boundary

Validation is generator-side and focused on source-data integrity before dbt
consumes the CSVs. It checks exact configured mixes, primary-key uniqueness,
foreign-key-like references, timestamp windows, subscription lifecycle state,
payment arithmetic, product prices, spend thresholds, and experiment eligibility.

## Extension Guidance

To change dataset shape, adjust YAML by domain rather than editing generation
logic first. If a new output table is a reference dimension, place it under
`dimensions`. If it is a testing or noisy-data fixture, place it under `testing`.
If it affects customer/subscriber lifecycle rules, keep it under `shared`. If it
affects purchases, product selection, spend caps, or billing mirrors, keep it
under `transactions`.
