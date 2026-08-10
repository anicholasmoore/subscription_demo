with source as (

    select * from {{ source('subscription_demo_raw', 'dim_product') }}

),

renamed as (

    select
        nullif(product_uuid, '') as product_uuid,
        nullif(product_nm, '') as product_name,
        product_category,
        case
            when is_subscription_discount_eligible = 'Y' then true
            when is_subscription_discount_eligible = 'N' then false
            else null
        end as is_subscription_discount_eligible,
        cast(usd_price as decimal(18, 2)) as usd_price_amount,
        try_cast(nullif(gem_cost, '') as decimal(18, 2)) as gem_cost_amount
    from source

)

select * from renamed
