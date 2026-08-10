with subscription_states as (

    select *
    from {{ ref('int_base_sub_model') }}

),

sequenced as (

    select
        subscription_states.*,
        lead(event_at) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
        ) as next_state_at
    from subscription_states

),

bounded as (

    select
        sequenced.*,
        event_at as state_start_at,
        least(
            coalesce(next_state_at, timestamptz 'infinity'),
            coalesce(
                case when cancellation_ind = 1 then renewal_at end,
                timestamptz 'infinity'
            )
        ) as state_end_at
    from sequenced

),

final as (

    select
        bounded.* exclude (next_state_at),
        event_date as state_start_date,
        case
            when state_end_at = timestamptz 'infinity' then null
            else cast(
                timezone('{{ var("business_timezone") }}', state_end_at)
                as date
            )
        end as state_end_date_exclusive
    from bounded

)

select *
from final
