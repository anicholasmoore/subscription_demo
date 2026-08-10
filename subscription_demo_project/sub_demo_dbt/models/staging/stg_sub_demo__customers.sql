with source as (

    select * from {{ source('subscription_demo_raw', 'customers') }}

),

renamed as (

    select
        cast(customer_id as bigint) as customer_id,
        status as customer_status,
        membership as membership_tier,
        platform,
        payer_segment,
        cast(join_dt as date) as join_date,
        cast(last_login_dt as date) as last_login_date,
        cast(last_update as date) as last_updated_date,
        case when status = 'Active' then true else false end as is_active_customer,
        case when membership = 'Paid' then true else false end as is_paid_member
    from source

)

select * from renamed
