# Transaction Generator Design

`transactions` owns premium in-game purchase generation and mirrored
subscription billing transactions.

## Inputs

- `data/customers.csv`
- `data/subscriber_events.csv`
- `data/dim_product.csv`
- `data/dim_subscription.csv`

## Outputs

- `data/transactions.csv`
- `data/transaction_run_summary.csv`

## Rules

Subscription transaction rows mirror every subscriber event with positive gross
payment. Organic rows use transaction patterns, product weights, customer active
windows, payer segment rules, spend caps, and subscription discounts.

Customer transaction patterns are assigned at exact configured rates:

- 50% `Steady`
- 35% `Seasonal`
- 15% `Erratic`

Payer segment behavior:

- `No Spend` customers use gems only and never buy gem bundles.
- `Any Spend` customers annualize below the High Spend threshold.
- `High Spend` customers annualize above $1,200 and below the configured cap.

Transaction subscription status is the transaction system's source-observed
status at checkout. It is intentionally separate from any canonical state that
dbt later derives from `subscriber_events`.
