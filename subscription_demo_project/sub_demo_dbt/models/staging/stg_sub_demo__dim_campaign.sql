with source as (

    select * from {{ source('subscription_demo_raw', 'dim_campaign') }}

),

renamed as (

    select
        nullif(campaign_uuid, '') as campaign_uuid,
        nullif(campaign_cd, '') as campaign_code,
        nullif(campaign_nm, '') as campaign_name,
        type as campaign_type,
        cast(benefit_duration_cycles as integer) as benefit_duration_cycles,
        cast(discount_amt as decimal(18, 2)) as discount_amount,
        cast(valid_start_dt as date) as valid_start_date,
        cast(valid_end_dt as date) as valid_end_date
    from source

)

select * from renamed
