with expected_dates as (

    select date_day
    from {{ ref('stg_sub_demo__dim_dates') }}

),

actual_dates as (

    select
        date_day,
        lag(date_day) over (order by date_day) as prior_date
    from {{ ref('dim_dates') }}

),

key_violations as (

    select coalesce(expected.date_day, actual.date_day) as date_day
    from expected_dates as expected
    full outer join actual_dates as actual
        on expected.date_day = actual.date_day
    where expected.date_day is null
        or actual.date_day is null

),

gap_violations as (

    select date_day
    from actual_dates
    where prior_date is not null
        and date_day <> prior_date + interval 1 day

),

fact_date_violations as (

    select fact_dates.date_day
    from (
        select event_date as date_day
        from {{ ref('stg_sub_demo__subscriber_events') }}
        union
        select order_date as date_day
        from {{ ref('stg_sub_demo__transactions') }}
    ) as fact_dates
    left join actual_dates
        on fact_dates.date_day = actual_dates.date_day
    where actual_dates.date_day is null

)

select 'date coverage' as violation, date_day
from key_violations

union all

select 'date contiguity' as violation, date_day
from gap_violations

union all

select 'fact date coverage' as violation, date_day
from fact_date_violations
