{% set additive_metrics = [
    'total_subscriber_count_beginning_of_period',
    'total_subscriber_count_end_of_period',
    'active_campaign_subscriber_count_beginning_of_period',
    'active_campaign_subscriber_count_end_of_period',
    'subscription_payment_count',
    'new_subscription_count',
    'resubscription_count',
    'renewal_count',
    'cancellation_request_count',
    'cancellation_reversal_count',
    'completed_cancellation_count',
    'opening_cohort_cancellation_count',
    'gross_subscription_payment_amount',
    'discount_subscription_payment_amount',
    'net_subscription_payment_amount',
    'transaction_count',
    'organic_transaction_count',
    'usd_transaction_count',
    'gem_transaction_count',
    'positive_charge_transaction_count',
    'discount_eligible_transaction_count',
    'subscription_discount_applied_transaction_count',
    'active_subscription_transaction_count',
    'gross_usd_amount',
    'discount_usd_amount',
    'net_usd_amount',
    'gross_gem_amount',
    'discount_gem_amount',
    'net_gem_amount',
    'organic_net_usd_amount',
    'active_subscription_net_usd_amount'
] %}

{% set metric_models = [
    'mart_subscription_metrics',
    'mart_subscription_metrics_by_tier',
    'mart_subscription_metrics_by_campaign'
] %}

with overall as (

    select *
    from {{ ref('mart_subscription_metrics') }}

),

tier_totals as (

    select
        time_grain,
        period_start_date,
        {% for metric in additive_metrics %}
        sum({{ metric }}) as {{ metric }},{% endfor %}
        sum(upgrade_out_count) as upgrade_count,
        sum(downgrade_out_count) as downgrade_count
    from {{ ref('mart_subscription_metrics_by_tier') }}
    group by time_grain, period_start_date

),

campaign_totals as (

    select
        time_grain,
        period_start_date,
        campaign_perspective,
        {% for metric in additive_metrics %}
        sum({{ metric }}) as {{ metric }},{% endfor %}
        sum(upgrade_count) as upgrade_count,
        sum(downgrade_count) as downgrade_count
    from {{ ref('mart_subscription_metrics_by_campaign') }}
    group by time_grain, period_start_date, campaign_perspective

),

additive_violations as (

    select
        'tier' as model_name,
        coalesce(overall.time_grain, tier.time_grain) as time_grain,
        coalesce(overall.period_start_date, tier.period_start_date)
            as period_start_date
    from overall
    full outer join tier_totals as tier
        on overall.time_grain = tier.time_grain
        and overall.period_start_date = tier.period_start_date
    where overall.time_grain is null
        {% for metric in additive_metrics %}
        or overall.{{ metric }} is distinct from coalesce(tier.{{ metric }}, 0)
        {% endfor %}
        or overall.upgrade_count is distinct from coalesce(tier.upgrade_count, 0)
        or overall.downgrade_count is distinct from coalesce(tier.downgrade_count, 0)

    union all

    select
        'campaign' as model_name,
        coalesce(expected.time_grain, campaign.time_grain) as time_grain,
        coalesce(expected.period_start_date, campaign.period_start_date)
            as period_start_date
    from overall as expected
    cross join (values ('actual'), ('last_touch'), ('acquisition'))
        as perspectives(campaign_perspective)
    full outer join campaign_totals as campaign
        on expected.time_grain = campaign.time_grain
        and expected.period_start_date = campaign.period_start_date
        and perspectives.campaign_perspective = campaign.campaign_perspective
    where expected.time_grain is null
        {% for metric in additive_metrics %}
        or expected.{{ metric }} is distinct from coalesce(campaign.{{ metric }}, 0)
        {% endfor %}
        or expected.upgrade_count
            is distinct from coalesce(campaign.upgrade_count, 0)
        or expected.downgrade_count
            is distinct from coalesce(campaign.downgrade_count, 0)

),

transaction_context_violations as (

    select 'overall' as model_name, mart.time_grain, mart.period_start_date
    from overall as mart
    left join {{ ref('int_transaction_period_metrics') }} as expected
        on mart.time_grain = expected.time_grain
        and mart.period_start_date = expected.period_start_date
    where mart.purchasing_customer_count
            is distinct from coalesce(expected.purchasing_customer_count, 0)
        or mart.active_subscription_purchasing_customer_count
            is distinct from coalesce(
                expected.active_subscription_purchasing_customer_count,
                0
            )

    union all

    select 'tier', mart.time_grain, mart.period_start_date
    from {{ ref('mart_subscription_metrics_by_tier') }} as mart
    left join {{ ref('int_transaction_tier_period_metrics') }} as expected
        on mart.time_grain = expected.time_grain
        and mart.period_start_date = expected.period_start_date
        and mart.subscription_id is not distinct from expected.subscription_id
        and mart.program_type = expected.program_type
    where mart.purchasing_customer_count
            is distinct from coalesce(expected.purchasing_customer_count, 0)
        or mart.active_subscription_purchasing_customer_count
            is distinct from coalesce(
                expected.active_subscription_purchasing_customer_count,
                0
            )

    union all

    select 'campaign', mart.time_grain, mart.period_start_date
    from {{ ref('mart_subscription_metrics_by_campaign') }} as mart
    left join {{ ref('int_transaction_campaign_period_metrics') }} as expected
        on mart.time_grain = expected.time_grain
        and mart.period_start_date = expected.period_start_date
        and mart.campaign_perspective = expected.campaign_perspective
        and mart.campaign_uuid is not distinct from expected.campaign_uuid
    where mart.purchasing_customer_count
            is distinct from coalesce(expected.purchasing_customer_count, 0)
        or mart.active_subscription_purchasing_customer_count
            is distinct from coalesce(
                expected.active_subscription_purchasing_customer_count,
                0
            )

),

kpi_violations as (

    {% for model_name in metric_models %}
    select '{{ model_name }}' as model_name, time_grain, period_start_date
    from {{ ref(model_name) }}
    where subscription_discount_rate is distinct from
            1.0 * discount_subscription_payment_amount
                / nullif(gross_subscription_payment_amount, 0)
        or churn_rate is distinct from
            1.0 * opening_cohort_cancellation_count
                / nullif(total_subscriber_count_beginning_of_period, 0)
        or average_usd_transaction_value is distinct from
            1.0 * net_usd_amount / nullif(usd_transaction_count, 0)
        or arpu is distinct from
            1.0 * active_subscription_net_usd_amount
                / nullif(average_total_subscriber_count, 0)
        or subscription_arpu is distinct from
            1.0 * net_subscription_payment_amount
                / nullif(average_total_subscriber_count, 0)
        or transactions_per_purchaser is distinct from
            1.0 * transaction_count / nullif(purchasing_customer_count, 0)
    {% if not loop.last %}union all{% endif %}
    {% endfor %}

    union all

    select 'mart_experiment_outcomes', cast(null as varchar), cast(null as date)
    from {{ ref('mart_experiment_outcomes') }}
    where exposure_count > assignment_count
        or exposed_subscription_count > exposure_count
        or exposed_subscription_count > subscription_count
        or exposure_rate is distinct from
            1.0 * exposure_count / nullif(assignment_count, 0)
        or subscription_rate is distinct from
            1.0 * subscription_count / nullif(assignment_count, 0)
        or exposed_subscription_rate is distinct from
            1.0 * exposed_subscription_count / nullif(exposure_count, 0)

)

select 'additive reconciliation' as violation, * from additive_violations
union all
select 'non-additive transaction context', * from transaction_context_violations
union all
select 'derived KPI formula', * from kpi_violations
