with source as (

    select * from {{ source('subscription_demo_raw', 'subscriber_events') }}

),

renamed as (

    select
        event_id,
        subscriber_id,
        cast(customer_id as bigint) as customer_id,
        event_nm as event_name,
        cast(event_dt as timestamptz) as event_at,
        cast(
            timezone(
                '{{ var("business_timezone") }}',
                cast(event_dt as timestamptz)
            ) as date
        ) as event_date,
        cast(insert_dt as timestamptz) as inserted_at,
        cast(renewal_dt as timestamptz) as renewal_at,
        nullif(subscription_id, 0) as subscription_id,
        nullif(pending_subscription_id, 0) as pending_subscription_id,
        cast(gross_payment_amt as decimal(18, 2)) as gross_payment_amount,
        cast(net_payment_amt as decimal(18, 2)) as net_payment_amount,
        cast(discount_amt as decimal(18, 2)) as discount_amount,
        nullif(active_campaign_id, '') as campaign_uuid,
        nullif(pending_campaign_cd, '') as pending_campaign_code,
        subscription_status
    from source

)

select * from renamed
