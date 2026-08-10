with source_transactions as (

    select transaction_id
    from {{ ref('stg_sub_demo__transactions') }}

),

transactions as (

    select *
    from {{ ref('fct_transactions_enriched') }}

),

key_violations as (

    select coalesce(source.transaction_id, fact.transaction_id) as transaction_id
    from source_transactions as source
    full outer join transactions as fact
        on source.transaction_id = fact.transaction_id
    where source.transaction_id is null
        or fact.transaction_id is null

),

subscription_charge_key_violations as (

    select coalesce(states.event_id, charges.subscription_event_id) as transaction_id
    from (
        select event_id, count(*) as event_count
        from {{ ref('fct_subscription_model') }}
        group by event_id
    ) as states
    full outer join (
        select subscription_event_id, count(*) as charge_count
        from transactions
        where transaction_type = 'subscription'
        group by subscription_event_id
    ) as charges
        on states.event_id = charges.subscription_event_id
    where states.event_id is null
        or charges.subscription_event_id is null
        or states.event_count is distinct from charges.charge_count

),

financial_violations as (

    select transaction_id
    from transactions
    where raw_cost_amount
            is distinct from gross_usd_amount + gross_gem_amount
        or discount_amount
            is distinct from discount_usd_amount + discount_gem_amount
        or final_charge_amount
            is distinct from net_usd_amount + net_gem_amount
        or final_charge_amount
            is distinct from raw_cost_amount - discount_amount
        or is_revenue_transaction
            is distinct from coalesce(currency_type = 'dollars', false)
        or has_positive_charge
            is distinct from coalesce(final_charge_amount > 0, false)

),

interval_violations as (

    select transactions.transaction_id
    from transactions
    left join {{ ref('int_subscription_state_intervals') }} as intervals
        on transactions.active_subscription_state_event_id = intervals.event_id
    where transactions.has_active_subscription
            is distinct from (
                transactions.active_subscription_state_event_id is not null
            )
        or (
            transactions.has_active_subscription
            and (
                intervals.event_id is null
                or transactions.active_subscription_version_id is null
                or transactions.customer_id is distinct from intervals.customer_id
                or transactions.ordered_at < intervals.state_start_at
                or transactions.ordered_at >= intervals.state_end_at
            )
        )
        or (
            transactions.source_subscription_status in (
                'Subscribed', 'Cancellation Requested'
            )
            and not transactions.has_active_subscription
        )
        or (
            transactions.source_subscription_status in (
                'Not Subscribed', 'Cancelled'
            )
            and transactions.has_active_subscription
        )
        or (
            not transactions.has_active_subscription
            and transactions.active_subscription_version_id is not null
        )

),

source_event_violations as (

    select transaction_id
    from transactions
    where (
        transaction_type = 'subscription'
        and (
            subscription_event_id is null
            or subscription_event_id
                is distinct from active_subscription_state_event_id
        )
    ) or (
        transaction_type = 'organic'
        and subscription_event_id is not null
    )

),

discount_violations as (

    select transaction_id
    from transactions
    where is_transaction_subscription_discount_eligible is distinct from coalesce(
        transaction_type = 'organic'
            and currency_type = 'dollars'
            and has_active_subscription
            and is_product_subscription_discount_eligible
            and active_purchase_discount_rate > 0,
        false
    )
        or is_subscription_discount_applied is distinct from coalesce(
            transaction_type = 'organic'
                and currency_type = 'dollars'
                and discount_amount > 0
                and has_active_subscription
                and is_product_subscription_discount_eligible
                and active_purchase_discount_rate > 0,
            false
        )
        or (
            is_subscription_discount_applied
            and discount_amount is distinct from round(
                raw_cost_amount * active_purchase_discount_rate,
                2
            )
        )

)

select 'source key parity' as violation, transaction_id
from key_violations

union all

select 'transaction grain' as violation, transaction_id
from transactions
group by transaction_id
having transaction_id is null or count(*) <> 1

union all

select 'subscription charge key parity' as violation, transaction_id
from subscription_charge_key_violations

union all

select 'financial projections' as violation, transaction_id
from financial_violations

union all

select 'subscription interval' as violation, transaction_id
from interval_violations

union all

select 'source event linkage' as violation, transaction_id
from source_event_violations

union all

select 'discount semantics' as violation, transaction_id
from discount_violations
