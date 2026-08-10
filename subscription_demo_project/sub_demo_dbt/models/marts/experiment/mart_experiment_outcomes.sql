select
    experiment_name,
    experiment_arm,
    count(distinct experiment_customer_uuid) as assignment_count,
    count(distinct case when exposed_date is not null then experiment_customer_uuid end)
        as exposure_count,
    count(distinct case when subscribed_date is not null then experiment_customer_uuid end)
        as subscription_count,
    count(distinct case
        when exposed_date is not null and subscribed_date is not null
            then experiment_customer_uuid
    end) as exposed_subscription_count,
    1.0 * exposure_count / nullif(assignment_count, 0) as exposure_rate,
    1.0 * subscription_count / nullif(assignment_count, 0) as subscription_rate,
    1.0 * exposed_subscription_count / nullif(exposure_count, 0)
        as exposed_subscription_rate,
    min(assigned_date) as first_assigned_date,
    max(assigned_date) as last_assigned_date,
    min(exposed_date) as first_exposed_date,
    max(exposed_date) as last_exposed_date,
    min(subscribed_date) as first_subscribed_date,
    max(subscribed_date) as last_subscribed_date
from {{ ref('stg_sub_demo__experiment_log') }}
group by experiment_name, experiment_arm
