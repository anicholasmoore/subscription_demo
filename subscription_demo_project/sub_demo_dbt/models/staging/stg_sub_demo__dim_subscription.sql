with source as (

    select * from {{ source('subscription_demo_raw', 'dim_subscription') }}

),

renamed as (

    select
        cast(subscription_version_id as bigint) as subscription_version_id,
        cast(subscription_id as bigint) as subscription_id,
        nullif(program_tp, '') as program_type,
        availability_phase,
        cast(amt as decimal(18, 2)) as subscription_amount,
        cast(purchase_discount as decimal(9, 4)) as purchase_discount_rate,
        cast(start_dt as date) as start_date,
        cast(end_dt as date) as end_date
    from source

)

select * from renamed
