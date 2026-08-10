with source as (

    select * from {{ source('subscription_demo_raw', 'experiment_log') }}

),

renamed as (

    select
        nullif(experiment_cust_uuid, '') as experiment_customer_uuid,
        nullif(experiment_nm, '') as experiment_name,
        nullif(experiment_arm, '') as experiment_arm,
        cast(customer_id as bigint) as customer_id,
        cast(assigned_dt as date) as assigned_date,
        try_cast(nullif(exposed_dt, '') as date) as exposed_date,
        try_cast(nullif(subscribed_dt, '') as date) as subscribed_date
    from source

),

final as (

    select
        *,
        exposed_date is not null as was_exposed,
        subscribed_date is not null as did_subscribe
    from renamed

)

select * from final
