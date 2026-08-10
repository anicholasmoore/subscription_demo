with source as (

    select * from {{ source('subscription_demo_raw', 'transactions') }}

),

renamed as (

    select
        transaction_id,
        cast(customer_id as bigint) as customer_id,
        platform,
        subscription_status,
        transaction_description,
        currency_type,
        cast(raw_cost_value as decimal(18, 2)) as raw_cost_amount,
        cast(discount_amount as decimal(18, 2)) as discount_amount,
        cast(final_charge_amount as decimal(18, 2)) as final_charge_amount,
        cast(order_dttm as timestamptz) as ordered_at,
        cast(
            timezone(
                '{{ var("business_timezone") }}',
                cast(order_dttm as timestamptz)
            ) as date
        ) as order_date,
        cast(insert_dttm as timestamptz) as inserted_at,
        nullif(product_uuid, '') as product_uuid,
        lower(nullif(transaction_type, '')) as transaction_type,
        source_event_id subscription_event_id, 
        case when currency_type = 'dollars' then true else false end as is_revenue_transaction,
        case when coalesce(final_charge_amount, 0) > 0 then true else false end as has_positive_charge
    from source

)

select * from renamed
