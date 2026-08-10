with daily_periodized as (

    select
        daily_metrics.*,
        periods.time_grain,
        periods.period_start_date,
        periods.period_end_date,
        periods.is_complete_period
    from {{ ref('int_subscription_daily_tier_metrics') }} as daily_metrics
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
        subscription_id,
        program_type,
        {{ subscription_stock_rollup_columns() }},
        {{ subscription_flow_rollup_columns(tier_movement=true) }},
        {{ subscription_payment_rollup_columns() }}
    from daily_periodized
    group by
        time_grain,
        period_start_date,
        subscription_id,
        program_type

),

opening_cohort_cancellations as (

    select
        time_grain,
        period_start_date,
        bop_subscription_id as subscription_id,
        bop_program_type as program_type,
        count(distinct cancellation_event_id) as opening_cohort_cancellation_count
    from {{ ref('int_subscription_opening_cohort_cancellations') }}
    group by
        time_grain,
        period_start_date,
        bop_subscription_id,
        bop_program_type

),

transaction_metrics as (

    select *
    from {{ ref('int_transaction_tier_period_metrics') }}

),

combined as (

    select
        subscription_metrics.time_grain,
        subscription_metrics.period_start_date,
        subscription_metrics.period_end_date,
        subscription_metrics.is_complete_period,
        subscription_metrics.subscription_id,
        subscription_metrics.program_type,
        {{ subscription_stock_metric_columns() }},
        {{ subscription_flow_metric_columns(tier_movement=true) }},
        coalesce(opening_cohort_cancellations.opening_cohort_cancellation_count, 0)
            as opening_cohort_cancellation_count,
        {{ subscription_payment_metric_columns() }},
        {{ transaction_metric_columns() }}
    from subscription_metrics
    left join opening_cohort_cancellations
        on subscription_metrics.time_grain = opening_cohort_cancellations.time_grain
        and subscription_metrics.period_start_date
            = opening_cohort_cancellations.period_start_date
        and subscription_metrics.subscription_id is not distinct from
            opening_cohort_cancellations.subscription_id
        and subscription_metrics.program_type = opening_cohort_cancellations.program_type
    left join transaction_metrics
        on subscription_metrics.time_grain = transaction_metrics.time_grain
        and subscription_metrics.period_start_date = transaction_metrics.period_start_date
        and subscription_metrics.subscription_id
            is not distinct from transaction_metrics.subscription_id
        and subscription_metrics.program_type = transaction_metrics.program_type

)

select
    *,
    {{ subscription_kpi_columns() }}
from combined
where
    total_subscriber_count_beginning_of_period <> 0
    or total_subscriber_count_end_of_period <> 0
    or average_total_subscriber_count <> 0
    or subscription_payment_count <> 0
    or new_subscription_count <> 0
    or resubscription_count <> 0
    or renewal_count <> 0
    or cancellation_request_count <> 0
    or cancellation_reversal_count <> 0
    or completed_cancellation_count <> 0
    or opening_cohort_cancellation_count <> 0
    or upgrade_in_count <> 0
    or upgrade_out_count <> 0
    or downgrade_in_count <> 0
    or downgrade_out_count <> 0
    or transaction_count <> 0
