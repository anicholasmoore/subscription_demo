with dates as (

    select date_day
    from {{ ref('int_dates') }}

),

tiers as (

    select distinct subscription_id, program_type
    from {{ ref('stg_sub_demo__dim_subscription') }}

    union all

    select cast(null as bigint), 'not_subscribed'

),

expected_tier_domain as (

    select dates.date_day, tiers.subscription_id, tiers.program_type
    from dates
    cross join tiers

),

calendar_bounds as (

    select min(date_day) as start_date, max(date_day) as end_date
    from dates

),

state_campaigns as (

    select
        intervals.state_start_date,
        intervals.state_end_date_exclusive,
        campaigns.campaign_perspective,
        campaigns.campaign_uuid
    from {{ ref('int_subscription_state_intervals') }} as intervals
    cross join lateral (
        values
            ('actual', actual_campaign_uuid),
            ('last_touch', last_touch_campaign_uuid),
            ('acquisition', acquisition_campaign_uuid)
    ) as campaigns(campaign_perspective, campaign_uuid)

),

campaign_bounds as (

    select
        campaign_perspective,
        campaign_uuid,
        greatest(
            calendar_bounds.start_date,
            cast(
                date_trunc('week', date_trunc('year', min(state_start_date)))
                as date
            )
        ) as start_date,
        least(
            calendar_bounds.end_date,
            cast(
                date_trunc(
                    'week',
                    date_trunc(
                        'year',
                        max(
                            coalesce(
                                state_end_date_exclusive,
                                calendar_bounds.end_date
                            )
                        )
                    ) + interval 1 year - interval 1 day
                ) + interval 6 day
                as date
            )
        ) as end_date
    from state_campaigns
    cross join calendar_bounds
    group by
        campaign_perspective,
        campaign_uuid,
        calendar_bounds.start_date,
        calendar_bounds.end_date

),

expected_campaign_domain as (

    select dates.date_day, bounds.campaign_perspective, bounds.campaign_uuid
    from campaign_bounds as bounds
    inner join dates
        on dates.date_day between bounds.start_date and bounds.end_date

),

tier_totals as (

    select
        date_day,
        sum(total_subscriber_count_beginning_of_period)
            as total_subscriber_count_beginning_of_period,
        sum(total_subscriber_count_end_of_period)
            as total_subscriber_count_end_of_period,
        sum(active_campaign_subscriber_count_beginning_of_period)
            as active_campaign_subscriber_count_beginning_of_period,
        sum(active_campaign_subscriber_count_end_of_period)
            as active_campaign_subscriber_count_end_of_period,
        sum(subscription_payment_count) as subscription_payment_count,
        sum(new_subscription_count) as new_subscription_count,
        sum(resubscription_count) as resubscription_count,
        sum(renewal_count) as renewal_count,
        sum(cancellation_request_count) as cancellation_request_count,
        sum(cancellation_reversal_count) as cancellation_reversal_count,
        sum(completed_cancellation_count) as completed_cancellation_count,
        sum(upgrade_out_count) as upgrade_count,
        sum(downgrade_out_count) as downgrade_count,
        sum(gross_subscription_payment_amount) as gross_subscription_payment_amount,
        sum(discount_subscription_payment_amount)
            as discount_subscription_payment_amount,
        sum(net_subscription_payment_amount) as net_subscription_payment_amount
    from {{ ref('int_subscription_daily_tier_metrics') }}
    group by date_day

),

campaign_totals as (

    select
        date_day,
        campaign_perspective,
        sum(total_subscriber_count_beginning_of_period)
            as total_subscriber_count_beginning_of_period,
        sum(total_subscriber_count_end_of_period)
            as total_subscriber_count_end_of_period,
        sum(active_campaign_subscriber_count_beginning_of_period)
            as active_campaign_subscriber_count_beginning_of_period,
        sum(active_campaign_subscriber_count_end_of_period)
            as active_campaign_subscriber_count_end_of_period,
        sum(subscription_payment_count) as subscription_payment_count,
        sum(new_subscription_count) as new_subscription_count,
        sum(resubscription_count) as resubscription_count,
        sum(renewal_count) as renewal_count,
        sum(cancellation_request_count) as cancellation_request_count,
        sum(cancellation_reversal_count) as cancellation_reversal_count,
        sum(completed_cancellation_count) as completed_cancellation_count,
        sum(upgrade_count) as upgrade_count,
        sum(downgrade_count) as downgrade_count,
        sum(gross_subscription_payment_amount) as gross_subscription_payment_amount,
        sum(discount_subscription_payment_amount)
            as discount_subscription_payment_amount,
        sum(net_subscription_payment_amount) as net_subscription_payment_amount
    from {{ ref('int_subscription_daily_campaign_metrics') }}
    group by date_day, campaign_perspective

),

overall_domain_violations as (

    select coalesce(expected.date_day, actual.date_day) as date_day
    from dates as expected
    full outer join {{ ref('int_subscription_daily_metrics') }} as actual
        on expected.date_day = actual.date_day
    where expected.date_day is null or actual.date_day is null

),

tier_domain_violations as (

    select coalesce(expected.date_day, actual.date_day) as date_day
    from expected_tier_domain as expected
    full outer join {{ ref('int_subscription_daily_tier_metrics') }} as actual
        on expected.date_day = actual.date_day
        and expected.subscription_id is not distinct from actual.subscription_id
        and expected.program_type = actual.program_type
    where expected.date_day is null or actual.date_day is null

),

campaign_domain_violations as (

    select coalesce(expected.date_day, actual.date_day) as date_day
    from expected_campaign_domain as expected
    full outer join {{ ref('int_subscription_daily_campaign_metrics') }} as actual
        on expected.date_day = actual.date_day
        and expected.campaign_perspective = actual.campaign_perspective
        and expected.campaign_uuid is not distinct from actual.campaign_uuid
    where expected.date_day is null or actual.date_day is null

),

reconciliation_violations as (

    select coalesce(overall.date_day, tier.date_day) as date_day
    from {{ ref('int_subscription_daily_metrics') }} as overall
    full outer join tier_totals as tier
        on overall.date_day = tier.date_day
    where overall.date_day is null or tier.date_day is null
        or overall.total_subscriber_count_beginning_of_period
            is distinct from tier.total_subscriber_count_beginning_of_period
        or overall.total_subscriber_count_end_of_period
            is distinct from tier.total_subscriber_count_end_of_period
        or overall.active_campaign_subscriber_count_beginning_of_period
            is distinct from tier.active_campaign_subscriber_count_beginning_of_period
        or overall.active_campaign_subscriber_count_end_of_period
            is distinct from tier.active_campaign_subscriber_count_end_of_period
        or overall.subscription_payment_count
            is distinct from tier.subscription_payment_count
        or overall.completed_cancellation_count
            is distinct from tier.completed_cancellation_count
        or overall.net_subscription_payment_amount
            is distinct from tier.net_subscription_payment_amount

    union all

    select overall.date_day
    from {{ ref('int_subscription_daily_metrics') }} as overall
    cross join (values ('actual'), ('last_touch'), ('acquisition'))
        as perspectives(campaign_perspective)
    left join campaign_totals as campaign
        on overall.date_day = campaign.date_day
        and perspectives.campaign_perspective = campaign.campaign_perspective
    where overall.total_subscriber_count_beginning_of_period
            is distinct from coalesce(campaign.total_subscriber_count_beginning_of_period, 0)
        or overall.total_subscriber_count_end_of_period
            is distinct from coalesce(campaign.total_subscriber_count_end_of_period, 0)
        or overall.subscription_payment_count
            is distinct from coalesce(campaign.subscription_payment_count, 0)
        or overall.completed_cancellation_count
            is distinct from coalesce(campaign.completed_cancellation_count, 0)
        or overall.net_subscription_payment_amount
            is distinct from coalesce(campaign.net_subscription_payment_amount, 0)

),

stock_violations as (

    select date_day
    from {{ ref('int_subscription_daily_metrics') }}
    where total_subscriber_count_beginning_of_period < 0
        or total_subscriber_count_end_of_period < 0
        or active_campaign_subscriber_count_beginning_of_period < 0
        or active_campaign_subscriber_count_end_of_period < 0
        or active_campaign_subscriber_count_beginning_of_period
            > total_subscriber_count_beginning_of_period
        or active_campaign_subscriber_count_end_of_period
            > total_subscriber_count_end_of_period

),

grain_violations as (

    select date_day
    from {{ ref('int_subscription_daily_metrics') }}
    group by date_day
    having date_day is null or count(*) <> 1

    union all

    select date_day
    from {{ ref('int_subscription_daily_tier_metrics') }}
    group by date_day, subscription_id, program_type
    having count(*) <> 1

    union all

    select date_day
    from {{ ref('int_subscription_daily_campaign_metrics') }}
    group by date_day, campaign_perspective, campaign_uuid
    having count(*) <> 1

),

source_reconciliation_violations as (

    select cast(null as date) as date_day
    from (
        select
            sum(subscription_payment_count) as payment_count,
            sum(new_subscription_count) as new_count,
            sum(resubscription_count) as resubscribe_count,
            sum(renewal_count) as renewal_count,
            sum(cancellation_request_count) as request_count,
            sum(cancellation_reversal_count) as reversal_count,
            sum(completed_cancellation_count) as cancellation_count,
            sum(upgrade_count) as upgrade_count,
            sum(downgrade_count) as downgrade_count,
            sum(gross_subscription_payment_amount) as gross_amount,
            sum(discount_subscription_payment_amount) as discount_amount,
            sum(net_subscription_payment_amount) as net_amount
        from {{ ref('int_subscription_daily_metrics') }}
    ) as actual
    cross join (
        select
            count(*) as payment_count,
            count(*) filter (where event_name = 'Subscribe') as new_count,
            count(*) filter (where event_name = 'Resubscribe') as resubscribe_count,
            count(*) filter (where event_name = 'Renew') as renewal_count,
            sum(gross_payment_amount) as gross_amount,
            sum(discount_amount) as discount_amount,
            sum(net_payment_amount) as net_amount
        from {{ ref('int_base_sub_model') }}
    ) as expected_states
    cross join (
        select
            count(*) filter (
                where lifecycle_event_name = 'Cancellation Request'
            ) as request_count,
            count(*) filter (
                where lifecycle_event_name = 'Reverse Cancellation Request'
            ) as reversal_count,
            count(*) filter (where lifecycle_event_name = 'Cancellation')
                as cancellation_count,
            count(*) filter (where lifecycle_event_name = 'Upgrade') as upgrade_count,
            count(*) filter (where lifecycle_event_name = 'Downgrade')
                as downgrade_count
        from {{ ref('int_subscription_lifecycle_context') }}
    ) as expected_lifecycle
    where actual.payment_count is distinct from expected_states.payment_count
        or actual.new_count is distinct from expected_states.new_count
        or actual.resubscribe_count is distinct from expected_states.resubscribe_count
        or actual.renewal_count is distinct from expected_states.renewal_count
        or actual.request_count is distinct from expected_lifecycle.request_count
        or actual.reversal_count is distinct from expected_lifecycle.reversal_count
        or actual.cancellation_count
            is distinct from expected_lifecycle.cancellation_count
        or actual.upgrade_count is distinct from expected_lifecycle.upgrade_count
        or actual.downgrade_count is distinct from expected_lifecycle.downgrade_count
        or actual.gross_amount is distinct from expected_states.gross_amount
        or actual.discount_amount is distinct from expected_states.discount_amount
        or actual.net_amount is distinct from expected_states.net_amount

)

select 'overall date domain' as violation, date_day from overall_domain_violations
union all
select 'tier date and dimension domain', date_day from tier_domain_violations
union all
select 'campaign active-range domain', date_day from campaign_domain_violations
union all
select 'daily additive reconciliation', date_day from reconciliation_violations
union all
select 'daily stock bounds', date_day from stock_violations
union all
select 'daily dimensional grain', date_day from grain_violations
union all
select 'daily source reconciliation', date_day
from source_reconciliation_violations
