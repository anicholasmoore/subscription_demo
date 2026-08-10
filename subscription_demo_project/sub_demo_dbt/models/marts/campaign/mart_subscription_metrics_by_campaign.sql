with daily_periodized as (

    select
        daily_metrics.*,
        periods.time_grain,
        periods.period_start_date,
        periods.period_end_date,
        periods.is_complete_period
    from {{ ref('int_subscription_daily_campaign_metrics') }} as daily_metrics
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
        campaign_perspective,
        campaign_uuid,
        any_value(campaign_code) as campaign_code,
        any_value(campaign_name) as campaign_name,
        {{ subscription_stock_rollup_columns() }},
        {{ subscription_flow_rollup_columns() }},
        {{ subscription_payment_rollup_columns() }}
    from daily_periodized
    group by
        time_grain,
        period_start_date,
        campaign_perspective,
        campaign_uuid

),

opening_cohort_campaigns as (

    select
        cancellations.cancellation_event_id,
        cancellations.time_grain,
        cancellations.period_start_date,
        campaigns.campaign_perspective,
        campaigns.campaign_uuid,
        campaigns.campaign_code,
        campaigns.campaign_name
    from {{ ref('int_subscription_opening_cohort_cancellations') }} as cancellations
    cross join lateral (
        values
            (
                'actual',
                cancellations.bop_actual_campaign_uuid,
                cancellations.bop_actual_campaign_code,
                cancellations.bop_actual_campaign_name
            ),
            (
                'last_touch',
                cancellations.bop_last_touch_campaign_uuid,
                cancellations.bop_last_touch_campaign_code,
                cancellations.bop_last_touch_campaign_name
            ),
            (
                'acquisition',
                cancellations.bop_acquisition_campaign_uuid,
                cancellations.bop_acquisition_campaign_code,
                cancellations.bop_acquisition_campaign_name
            )
    ) as campaigns(
        campaign_perspective,
        campaign_uuid,
        campaign_code,
        campaign_name
    )

),

opening_cohort_cancellations as (

    select
        time_grain,
        period_start_date,
        campaign_perspective,
        campaign_uuid,
        any_value(campaign_code) as campaign_code,
        any_value(campaign_name) as campaign_name,
        count(distinct cancellation_event_id) as opening_cohort_cancellation_count
    from opening_cohort_campaigns
    group by
        time_grain,
        period_start_date,
        campaign_perspective,
        campaign_uuid

),

transaction_metrics as (

    select *
    from {{ ref('int_transaction_campaign_period_metrics') }}

),

subscription_and_transactions as (

    select
        coalesce(subscription_metrics.time_grain, transaction_metrics.time_grain)
            as time_grain,
        coalesce(
            subscription_metrics.period_start_date,
            transaction_metrics.period_start_date
        ) as period_start_date,
        coalesce(subscription_metrics.period_end_date, transaction_metrics.period_end_date)
            as period_end_date,
        coalesce(
            subscription_metrics.is_complete_period,
            transaction_metrics.is_complete_period
        ) as is_complete_period,
        coalesce(
            subscription_metrics.campaign_perspective,
            transaction_metrics.campaign_perspective
        ) as campaign_perspective,
        coalesce(subscription_metrics.campaign_uuid, transaction_metrics.campaign_uuid)
            as campaign_uuid,
        coalesce(subscription_metrics.campaign_code, transaction_metrics.campaign_code)
            as campaign_code,
        coalesce(subscription_metrics.campaign_name, transaction_metrics.campaign_name)
            as campaign_name,
        {{ subscription_stock_metric_columns() }},
        {{ subscription_flow_metric_columns() }},
        {{ subscription_payment_metric_columns() }},
        {{ transaction_metric_columns() }}
    from subscription_metrics
    full outer join transaction_metrics
        on subscription_metrics.time_grain = transaction_metrics.time_grain
        and subscription_metrics.period_start_date = transaction_metrics.period_start_date
        and subscription_metrics.campaign_perspective
            = transaction_metrics.campaign_perspective
        and subscription_metrics.campaign_uuid
            is not distinct from transaction_metrics.campaign_uuid

),

combined as (

    select
        subscription_and_transactions.*,
        coalesce(opening_cohort_cancellations.opening_cohort_cancellation_count, 0)
            as opening_cohort_cancellation_count
    from subscription_and_transactions
    left join opening_cohort_cancellations
        on subscription_and_transactions.time_grain
            = opening_cohort_cancellations.time_grain
        and subscription_and_transactions.period_start_date
            = opening_cohort_cancellations.period_start_date
        and subscription_and_transactions.campaign_perspective
            = opening_cohort_cancellations.campaign_perspective
        and subscription_and_transactions.campaign_uuid
            is not distinct from opening_cohort_cancellations.campaign_uuid

),

final as (

    select
        *,
        {{ subscription_kpi_columns() }}
    from combined

)

select *
from final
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
    or upgrade_count <> 0
    or downgrade_count <> 0
    or transaction_count <> 0
