with transactions as (

    select *
    from {{ ref('stg_sub_demo__transactions') }}

),

products as (

    select *
    from {{ ref('stg_sub_demo__dim_product') }}

),

subscription_intervals as (

    select *
    from {{ ref('int_subscription_state_intervals') }}

),

subscription_plans as (

    select *
    from {{ ref('stg_sub_demo__dim_subscription') }}

),

enriched as (

    select
        transactions.transaction_id,
        transactions.customer_id,
        transactions.platform,
        transactions.subscription_status as source_subscription_status,
        transactions.transaction_description,
        transactions.transaction_type,
        transactions.subscription_event_id,
        transactions.currency_type,
        transactions.raw_cost_amount,
        transactions.discount_amount,
        transactions.final_charge_amount,
        transactions.ordered_at,
        transactions.order_date,
        transactions.inserted_at,
        transactions.is_revenue_transaction,
        transactions.has_positive_charge,
        transactions.product_uuid,
        products.product_name,
        products.product_category,
        products.is_subscription_discount_eligible
            as is_product_subscription_discount_eligible,
        products.usd_price_amount,
        products.gem_cost_amount,
        subscription_intervals.event_id as active_subscription_state_event_id,
        subscription_intervals.subscriber_id,
        subscription_intervals.subscription_id as active_subscription_id,
        subscription_plans.subscription_version_id
            as active_subscription_version_id,
        subscription_intervals.program_type as active_subscription_program_type,
        subscription_plans.purchase_discount_rate as active_purchase_discount_rate,
        subscription_intervals.event_id is not null as has_active_subscription,
        coalesce(
            transactions.transaction_type = 'organic'
                and transactions.currency_type = 'dollars'
                and subscription_intervals.event_id is not null
                and products.is_subscription_discount_eligible
                and subscription_plans.purchase_discount_rate > 0,
            false
        ) as is_transaction_subscription_discount_eligible,
        coalesce(
            transactions.transaction_type = 'organic'
                and transactions.currency_type = 'dollars'
                and transactions.discount_amount > 0
                and subscription_intervals.event_id is not null
                and products.is_subscription_discount_eligible
                and subscription_plans.purchase_discount_rate > 0,
            false
        ) as is_subscription_discount_applied,
        case
            when transactions.currency_type = 'dollars'
                then transactions.raw_cost_amount
            else cast(0 as decimal(18, 2))
        end as gross_usd_amount,
        case
            when transactions.currency_type = 'dollars'
                then transactions.discount_amount
            else cast(0 as decimal(18, 2))
        end as discount_usd_amount,
        case
            when transactions.currency_type = 'dollars'
                then transactions.final_charge_amount
            else cast(0 as decimal(18, 2))
        end as net_usd_amount,
        case
            when transactions.currency_type = 'gems'
                then transactions.raw_cost_amount
            else cast(0 as decimal(18, 2))
        end as gross_gem_amount,
        case
            when transactions.currency_type = 'gems'
                then transactions.discount_amount
            else cast(0 as decimal(18, 2))
        end as discount_gem_amount,
        case
            when transactions.currency_type = 'gems'
                then transactions.final_charge_amount
            else cast(0 as decimal(18, 2))
        end as net_gem_amount
    from transactions
    left join products
        on transactions.product_uuid = products.product_uuid
    left join subscription_intervals
        on transactions.customer_id = subscription_intervals.customer_id
        and transactions.ordered_at >= subscription_intervals.state_start_at
        and transactions.ordered_at < subscription_intervals.state_end_at
    left join subscription_plans
        on subscription_intervals.subscription_id = subscription_plans.subscription_id
        and transactions.order_date between
            subscription_plans.start_date and subscription_plans.end_date

)

select *
from enriched
