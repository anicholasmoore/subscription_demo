with expected_periods as (

    select distinct periods.time_grain, periods.period_start_date
    from {{ ref('int_dates') }} as dates
    cross join lateral (
        {{ reporting_period_values('dates') }}
    ) as periods(time_grain, period_start_date, period_end_date, is_complete_period)

),

tiers as (

    select distinct subscription_id, program_type
    from {{ ref('stg_sub_demo__dim_subscription') }}

    union all

    select cast(null as bigint), 'not_subscribed'

),

overall_violations as (

    select
        coalesce(expected.time_grain, actual.time_grain) as time_grain,
        coalesce(expected.period_start_date, actual.period_start_date)
            as period_start_date
    from expected_periods as expected
    full outer join {{ ref('mart_subscription_metrics') }} as actual
        on expected.time_grain = actual.time_grain
        and expected.period_start_date = actual.period_start_date
    where expected.time_grain is null or actual.time_grain is null

    union all

    select time_grain, period_start_date
    from {{ ref('mart_subscription_metrics') }}
    group by time_grain, period_start_date
    having count(*) <> 1

),

tier_violations as (

    select time_grain, period_start_date
    from {{ ref('mart_subscription_metrics_by_tier') }}
    group by time_grain, period_start_date, subscription_id, program_type
    having count(*) <> 1

    union all

    select mart.time_grain, mart.period_start_date
    from {{ ref('mart_subscription_metrics_by_tier') }} as mart
    left join expected_periods
        on mart.time_grain = expected_periods.time_grain
        and mart.period_start_date = expected_periods.period_start_date
    left join tiers
        on mart.subscription_id is not distinct from tiers.subscription_id
        and mart.program_type = tiers.program_type
    where expected_periods.time_grain is null
        or tiers.program_type is null
        or (
            mart.total_subscriber_count_beginning_of_period = 0
            and mart.total_subscriber_count_end_of_period = 0
            and mart.average_total_subscriber_count = 0
            and mart.subscription_payment_count = 0
            and mart.cancellation_request_count = 0
            and mart.cancellation_reversal_count = 0
            and mart.completed_cancellation_count = 0
            and mart.opening_cohort_cancellation_count = 0
            and mart.upgrade_in_count = 0
            and mart.upgrade_out_count = 0
            and mart.downgrade_in_count = 0
            and mart.downgrade_out_count = 0
            and mart.transaction_count = 0
        )

),

campaign_violations as (

    select time_grain, period_start_date
    from {{ ref('mart_subscription_metrics_by_campaign') }}
    group by time_grain, period_start_date, campaign_perspective, campaign_uuid
    having count(*) <> 1

    union all

    select campaign.time_grain, campaign.period_start_date
    from {{ ref('mart_subscription_metrics_by_campaign') }} as campaign
    left join {{ ref('stg_sub_demo__dim_campaign') }} as dimensions
        on campaign.campaign_uuid = dimensions.campaign_uuid
    where campaign.time_grain not in (
        'daily', 'weekly', 'monthly', 'quarterly', 'annual'
    )
        or campaign.campaign_perspective not in (
            'actual', 'last_touch', 'acquisition'
        )
        or (
            campaign.campaign_uuid is null
            and (
                campaign.campaign_code is not null
                or campaign.campaign_name is distinct from 'n/a'
            )
        )
        or (
            campaign.campaign_uuid is not null
            and (
                campaign.campaign_code is distinct from dimensions.campaign_code
                or campaign.campaign_name is distinct from dimensions.campaign_name
            )
        )
        or (
            campaign.total_subscriber_count_beginning_of_period = 0
            and campaign.total_subscriber_count_end_of_period = 0
            and campaign.average_total_subscriber_count = 0
            and campaign.subscription_payment_count = 0
            and campaign.cancellation_request_count = 0
            and campaign.cancellation_reversal_count = 0
            and campaign.completed_cancellation_count = 0
            and campaign.opening_cohort_cancellation_count = 0
            and campaign.upgrade_count = 0
            and campaign.downgrade_count = 0
            and campaign.transaction_count = 0
        )

),

expected_experiments as (

    select
        experiment_name,
        experiment_arm,
        count(distinct experiment_customer_uuid) as assignment_count,
        count(distinct experiment_customer_uuid) filter (
            where exposed_date is not null
        ) as exposure_count,
        count(distinct experiment_customer_uuid) filter (
            where subscribed_date is not null
        ) as subscription_count,
        count(distinct experiment_customer_uuid) filter (
            where exposed_date is not null and subscribed_date is not null
        ) as exposed_subscription_count,
        min(assigned_date) as first_assigned_date,
        max(assigned_date) as last_assigned_date,
        min(exposed_date) as first_exposed_date,
        max(exposed_date) as last_exposed_date,
        min(subscribed_date) as first_subscribed_date,
        max(subscribed_date) as last_subscribed_date
    from {{ ref('stg_sub_demo__experiment_log') }}
    group by experiment_name, experiment_arm

),

experiment_violations as (

    select coalesce(expected.experiment_name, actual.experiment_name) as experiment_name
    from expected_experiments as expected
    full outer join {{ ref('mart_experiment_outcomes') }} as actual
        on expected.experiment_name = actual.experiment_name
        and expected.experiment_arm = actual.experiment_arm
    where expected.experiment_name is null or actual.experiment_name is null
        or expected.assignment_count is distinct from actual.assignment_count
        or expected.exposure_count is distinct from actual.exposure_count
        or expected.subscription_count is distinct from actual.subscription_count
        or expected.exposed_subscription_count
            is distinct from actual.exposed_subscription_count
        or expected.first_assigned_date is distinct from actual.first_assigned_date
        or expected.last_assigned_date is distinct from actual.last_assigned_date
        or expected.first_exposed_date is distinct from actual.first_exposed_date
        or expected.last_exposed_date is distinct from actual.last_exposed_date
        or expected.first_subscribed_date is distinct from actual.first_subscribed_date
        or expected.last_subscribed_date is distinct from actual.last_subscribed_date

    union all

    select experiment_name
    from {{ ref('stg_sub_demo__experiment_log') }}
    where was_exposed is distinct from (exposed_date is not null)
        or did_subscribe is distinct from (subscribed_date is not null)
        or (exposed_date is not null and exposed_date < assigned_date)
        or (
            subscribed_date is not null
            and (exposed_date is null or subscribed_date < exposed_date)
        )

)

select 'overall period domain or grain' as violation, * from overall_violations
union all
select 'tier grain, domain, or zero row', * from tier_violations
union all
select 'campaign grain, domain, or zero row', * from campaign_violations
union all
select
    'experiment grain or reconciliation',
    cast(null as varchar) as time_grain,
    cast(null as date) as period_start_date
from experiment_violations
