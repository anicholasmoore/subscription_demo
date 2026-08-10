# Dimension Generator Design

`dimensions` owns stable reference tables used by subscriber and transaction
generation.

## Outputs

| Asset | Purpose |
| --- | --- |
| `data/dim_campaign.csv` | Campaign codes, types, discount amounts, benefit duration, and validity windows. |
| `data/dim_product.csv` | Product catalog used by transaction generation. |
| `data/dim_subscription.csv` | Subscription tiers and dated Dungeon Master availability versions. |

## Config

Settings live in `dim_generation.yml`.

Important rules:

- `dim_campaign` currently generates 150 campaigns.
- `dim_product` uses literal `NULL` for non-applicable gem costs.
- Non-gem product gem costs target 85% of direct USD value.
- `subscription_id` is stable across availability versions.
- `subscription_version_id` is unique per dated availability row.
- Dungeon Master has one Experimental row and one All Users row.

All generated dimension dates are ISO `YYYY-MM-DD`.
