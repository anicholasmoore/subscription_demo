with daily_periodized as (

    select
        daily_metrics.*,
        periods.time_grain,
        periods.period_start_date,
        periods.period_end_date,
        periods.is_complete_period
    from {{ ref('int_subscription_daily_metrics') }} as daily_metrics
    inner join {{ ref('int_dates') }} as dates
        on daily_metrics.date_day = dates.date_day
    cross join lateral (
        {{ reporting_period_values('dates') }}
    ) as periods(
        time_grain,
        period_start_date,
        period_end_date,
        is_complete_period
    )

),

subscription_metrics as (

    select
        time_grain,
        period_start_date,
        max(period_end_date) as period_end_date,
        bool_and(is_complete_period) as is_complete_period,
        {{ subscription_stock_rollup_columns() }},
        {{ subscription_flow_rollup_columns() }},
        {{ subscription_payment_rollup_columns() }}
    from daily_periodized
    group by time_grain, period_start_date

),

opening_cohort_cancellations as (

    select
        time_grain,
        period_start_date,
        count(distinct cancellation_event_id) as opening_cohort_cancellation_count
    from {{ ref('int_subscription_opening_cohort_cancellations') }}
    group by time_grain, period_start_date

),

transaction_metrics as (

    select *
    from {{ ref('int_transaction_period_metrics') }}

),

combined as (

    select
        subscription_metrics.time_grain,
        subscription_metrics.period_start_date,
        subscription_metrics.period_end_date,
        subscription_metrics.is_complete_period,
        {{ subscription_stock_metric_columns() }},
        {{ subscription_flow_metric_columns() }},
        coalesce(opening_cohort_cancellations.opening_cohort_cancellation_count, 0)
            as opening_cohort_cancellation_count,
        {{ subscription_payment_metric_columns() }},
        {{ transaction_metric_columns() }}
    from subscription_metrics
    left join opening_cohort_cancellations
        on subscription_metrics.time_grain = opening_cohort_cancellations.time_grain
        and subscription_metrics.period_start_date
            = opening_cohort_cancellations.period_start_date
    left join transaction_metrics
        on subscription_metrics.time_grain = transaction_metrics.time_grain
        and subscription_metrics.period_start_date = transaction_metrics.period_start_date

)

select
    *,
    {{ subscription_kpi_columns() }}
from combined
