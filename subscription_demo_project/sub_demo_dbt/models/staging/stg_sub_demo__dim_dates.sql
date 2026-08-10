with source as (

    select * from {{ source('subscription_demo_raw', 'dim_dates') }}

),

renamed as (

    select
        cast(date_day as date) as date_day
    from source

)

select *
from renamed
