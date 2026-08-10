with transactions as (

    select *
    from {{ ref('int_transactions_processed') }}

),

dates as (

    select *
    from {{ ref('int_dates') }}

),

periodized as (

    select
        transactions.*,
        coalesce(
            transactions.active_subscription_program_type,
            'not_subscribed'
        ) as program_type,
        transactions.active_subscription_id as subscription_id,
        periods.time_grain,
        periods.period_start_date,
        periods.period_end_date,
        periods.is_complete_period
    from transactions
    inner join dates
        on transactions.order_date = dates.date_day
    cross join lateral (
        {{ reporting_period_values('dates') }}
    ) as periods(time_grain, period_start_date, period_end_date, is_complete_period)

)

select
    time_grain,
    period_start_date,
    max(period_end_date) as period_end_date,
    bool_and(is_complete_period) as is_complete_period,
    subscription_id,
    program_type,
    {{ transaction_aggregate_columns() }}
from periodized
group by time_grain, period_start_date, subscription_id, program_type
