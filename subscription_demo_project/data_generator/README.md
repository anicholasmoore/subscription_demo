# Subscription Demo Data Generator

This package creates the clean synthetic source data used by the subscription demo.
It does not run or modify dbt.

## Setup

Install the repository's direct dependencies from the repository root, then
enter the subscription project:

```powershell
python -m pip install -r requirements.txt
cd subscription_demo_project
```

The generator code uses the Python standard library plus `PyYAML`. `tzdata` from
the same requirements file supports `zoneinfo` timezone loading on Windows.

For the complete generator-to-mart flow, see the
[architecture overview](../docs/architecture.md).

## Run The Full Pipeline

Run from `subscription_demo_project`:

```powershell
python -m data_generator.pipeline
```

For a faster check that skips the large transaction table:

```powershell
python -m data_generator.pipeline --skip-transactions
```

## Pipeline Order

| Step | Command | Outputs |
| --- | --- | --- |
| Dimensions | `python -m data_generator.dimensions.dim_generator` | `data/dim_dates.csv`, `data/dim_campaign.csv`, `data/dim_product.csv`, `data/dim_subscription.csv` |
| Customers | `python -m data_generator.shared.customer_gen` | `data/customers.csv` |
| Testing | `python -m data_generator.testing.testing_generator` | `data/experiment_log.csv` |
| Subscribers | `python -m data_generator.shared.subscriber_gen` | `data/subscriber_events.csv`, `data/subscriber_event_run_summary.csv` |
| Transactions | `python -m data_generator.transactions.transaction_gen` | `data/transactions.csv`, `data/transaction_run_summary.csv` |

The runner also supports partial runs:

```powershell
python -m data_generator.pipeline --stop-after testing
python -m data_generator.pipeline --start-at subscribers --skip-transactions
```

The YAML configuration files contain fixed random seeds, so the same
configuration produces the same dataset. Generated CSVs and the DuckDB file are
build artifacts rather than checked-in source files.

## Load The Raw Tables

After generation, load the eight dbt source assets into DuckDB:

```powershell
python load_raw_to_duckdb.py
```

The loader validates every CSV header and value against an explicit schema, then
atomically creates or replaces the matching `_raw` tables. The two
`*_run_summary.csv` files are generator QA outputs and are not dbt sources.

To validate all source files without changing a database:

```powershell
python load_raw_to_duckdb.py --dry-run
```

See `python load_raw_to_duckdb.py --help` for alternate data/database paths or
selective loads.

## Package Layout

| Folder | Purpose |
| --- | --- |
| `data_generator/shared` | Shared config loader plus customer and subscriber lifecycle generation. |
| `data_generator/dimensions` | Reference dimensions: campaign, product, and subscription. |
| `data_generator/testing` | Testing fixtures such as `experiment_log`; future noisy-data injection belongs here. |
| `data_generator/transactions` | Organic and subscription transaction generation and validation. |

## Current Output Scale

The current checked configuration produces:

| Asset | Rows |
| --- | ---: |
| `dim_dates.csv` | 2,308 |
| `customers.csv` | 100,000 |
| `dim_campaign.csv` | 150 |
| `dim_product.csv` | 30 |
| `dim_subscription.csv` | 5 |
| `experiment_log.csv` | 8,500 |
| `subscriber_events.csv` | 517,628 |
| `transactions.csv` | about 2.1 million |

## Change Dataset Size Or Shape

Edit YAML first, then rerun the pipeline.

| Change | Config |
| --- | --- |
| Customer population size, ID range, active/paid rates, platforms, payer segments | `shared/customer_generation.yml` |
| Subscription penetration, churn behavior, tier timing, Dungeon Master rules, campaign behavior | `shared/subscriber_events.yml` |
| Campaign count/type mix, product catalog, subscription tier reference rows | `dimensions/dim_generation.yml` |
| Experiment size, conversion rate, treatment/control ratio | `testing/testing_generation.yml` |
| Transaction volume, product weights, spend caps, pattern mix, currency behavior | `transactions/transaction_generation.yml` |

For example, a smaller dataset starts with `shared/customer_generation.yml`:
lower `customer_generation.count`, then adjust any downstream targets that are
absolute counts, such as `testing_generation.experiment.target_subscribed_count`.

## Validation

Each generator validates before writing or as part of generation:

- Customer validation checks exact configured counts and customer-date/status rules.
- Dimension validation checks IDs, prices, campaign windows, subscription versions, and gem pricing ratio.
- Testing validation checks experiment arm counts, eligibility windows, exposure dates, and subscribed-adopter count.
- Subscriber validation checks lifecycle sequencing, payment math, campaign references, experiment access, and final-state targets.
- Transaction validation checks mirrored subscription charges, product references, spend rules, pattern mix, and timestamp constraints.

Generate only the date source and load it into the development DuckDB database with:

```powershell
python -m data_generator.dimensions.dim_generator --dates-only --load-dates-duckdb sub_demo_db.duckdb
```

The configured business timezone is `America/Chicago`; dbt uses the same timezone
when assigning timestamped events and transactions to calendar dates.

## Design Docs

- `DESIGN.md` covers the package architecture and refactor decisions.
- `shared/DESIGN.md` covers customer and subscriber generation.
- `dimensions/DESIGN.md` covers reference dimensions.
- `testing/DESIGN.md` covers experiment fixture generation.
- `transactions/DESIGN.md` covers transaction generation.
