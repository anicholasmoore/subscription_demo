# Shared Generator Design

`shared` contains customer generation, subscriber lifecycle generation, and the
typed config loader used by those generators plus transactions.

## Customer Generation

`customer_gen.py` writes `data/customers.csv` from `customer_generation.yml`.
It creates 100,000 deterministic customers with exact configured mixes for
status, membership, platform, payer segment, and subscription history.

Key rules:

- `Paid` customers are always `Ever Subscribed`.
- `No Spend` customers cannot be `Paid`.
- `status` is derived from `last_login_dt` relative to the configured as-of date.
- Customer dates keep the existing `M/D/YYYY` source-system format.

## Subscriber Generation

`subscriber_gen.py` reads customers plus dimension/testing assets:

- `data/customers.csv`
- `data/dim_campaign.csv`
- `data/dim_subscription.csv`
- `data/experiment_log.csv`

It writes `data/subscriber_events.csv` and
`data/subscriber_event_run_summary.csv`.

Subscriber events include subscribe, renew, upgrade, downgrade, campaign
application, cancellation request, cancellation reversal, cancellation, and
resubscribe. Positive-payment events carry `gross_payment_amt`, `discount_amt`,
and `net_payment_amt`.

`subscriber_id` identifies one uninterrupted subscription episode. A customer
gets a new `subscriber_id` after cancellation and later resubscription.
