with dates as (

    select *
    from {{ ref('stg_sub_demo__dim_dates') }}

),

calendar_attributes as (

    select
        date_day,
        cast(date_part('isodow', date_day) as integer) as iso_day_of_week,
        strftime(date_day, '%A') as day_name,
        cast(date_part('day', date_day) as integer) as day_of_month,
        cast(date_part('doy', date_day) as integer) as day_of_year,
        cast(date_trunc('week', date_day) as date) as week_start_date,
        cast(date_trunc('week', date_day) + interval 6 day as date) as week_end_date,
        cast(date_part('week', date_day) as integer) as iso_week_number,
        cast(date_part('isoyear', date_day) as integer) as iso_week_year,
        strftime(date_day, '%G-W%V') as year_week,
        cast(date_trunc('month', date_day) as date) as month_start_date,
        cast(last_day(date_day) as date) as month_end_date,
        cast(date_part('month', date_day) as integer) as month_number,
        strftime(date_day, '%B') as month_name,
        strftime(date_day, '%Y-%m') as year_month,
        cast(date_trunc('quarter', date_day) as date) as quarter_start_date,
        cast(date_trunc('quarter', date_day) + interval 3 month - interval 1 day as date)
            as quarter_end_date,
        cast(date_part('quarter', date_day) as integer) as quarter_number,
        concat(
            cast(date_part('year', date_day) as integer),
            '-Q',
            cast(date_part('quarter', date_day) as integer)
        ) as year_quarter,
        cast(date_trunc('year', date_day) as date) as year_start_date,
        cast(date_trunc('year', date_day) + interval 1 year - interval 1 day as date)
            as year_end_date,
        cast(date_part('year', date_day) as integer) as calendar_year,
        min(date_day) over () as reporting_start_date,
        max(date_day) over () as reporting_end_date
    from dates

),

final as (

    select
        *,
        week_start_date >= reporting_start_date
            and week_end_date <= reporting_end_date as is_complete_week,
        month_start_date >= reporting_start_date
            and month_end_date <= reporting_end_date as is_complete_month,
        quarter_start_date >= reporting_start_date
            and quarter_end_date <= reporting_end_date as is_complete_quarter,
        year_start_date >= reporting_start_date
            and year_end_date <= reporting_end_date as is_complete_year
    from calendar_attributes

)

select *
from final
