{% set additive_metrics = [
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

with expected_periods as (

    select distinct periods.time_grain, periods.period_start_date
    from {{ ref('fct_transactions_enriched') }} as transactions
    inner join {{ ref('int_dates') }} as dates
        on transactions.order_date = dates.date_day
    cross join lateral (
        {{ reporting_period_values('dates') }}
    ) as periods(time_grain, period_start_date, period_end_date, is_complete_period)

),

overall as (

    select *
    from {{ ref('int_transaction_period_metrics') }}

),

tier_totals as (

    select
        time_grain,
        period_start_date,
        {% for metric in additive_metrics %}
        sum({{ metric }}) as {{ metric }}{% if not loop.last %},{% endif %}
        {% endfor %}
    from {{ ref('int_transaction_tier_period_metrics') }}
    group by time_grain, period_start_date

),

campaign_totals as (

    select
        time_grain,
        period_start_date,
        campaign_perspective,
        {% for metric in additive_metrics %}
        sum({{ metric }}) as {{ metric }}{% if not loop.last %},{% endif %}
        {% endfor %}
    from {{ ref('int_transaction_campaign_period_metrics') }}
    group by time_grain, period_start_date, campaign_perspective

),

domain_violations as (

    select
        coalesce(expected.time_grain, actual.time_grain) as time_grain,
        coalesce(expected.period_start_date, actual.period_start_date)
            as period_start_date
    from expected_periods as expected
    full outer join overall as actual
        on expected.time_grain = actual.time_grain
        and expected.period_start_date = actual.period_start_date
    where expected.time_grain is null or actual.time_grain is null

),

grain_violations as (

    select time_grain, period_start_date
    from overall
    group by time_grain, period_start_date
    having count(*) <> 1

    union all

    select time_grain, period_start_date
    from {{ ref('int_transaction_tier_period_metrics') }}
    group by time_grain, period_start_date, subscription_id, program_type
    having count(*) <> 1

    union all

    select time_grain, period_start_date
    from {{ ref('int_transaction_campaign_period_metrics') }}
    group by time_grain, period_start_date, campaign_perspective, campaign_uuid
    having count(*) <> 1

),

tier_violations as (

    select
        coalesce(overall.time_grain, tier.time_grain) as time_grain,
        coalesce(overall.period_start_date, tier.period_start_date)
            as period_start_date
    from overall
    full outer join tier_totals as tier
        on overall.time_grain = tier.time_grain
        and overall.period_start_date = tier.period_start_date
    where overall.time_grain is null or tier.time_grain is null
        {% for metric in additive_metrics %}
        or overall.{{ metric }} is distinct from tier.{{ metric }}
        {% endfor %}

),

campaign_violations as (

    select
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
    where expected.time_grain is null or campaign.time_grain is null
        {% for metric in additive_metrics %}
        or expected.{{ metric }} is distinct from campaign.{{ metric }}
        {% endfor %}

)

select 'five-grain period domain' as violation, * from domain_violations
union all
select 'period metric grain', * from grain_violations
union all
select 'tier additive reconciliation', * from tier_violations
union all
select 'campaign additive reconciliation', * from campaign_violations
