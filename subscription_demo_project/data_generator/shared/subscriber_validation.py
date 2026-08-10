"""Validation rules for generated future-state subscriber events."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Protocol

from data_generator.shared.config import SubscriberGeneratorConfig


UTC_TZ = timezone.utc


class CustomerRecord(Protocol):
    customer_id: str
    membership: str
    subscription_history: str


class CampaignRecord(Protocol):
    campaign_uuid: str
    campaign_cd: str
    campaign_type: str
    benefit_duration_cycles: int
    discount_amt: Decimal


class SubscriptionPlanRecord(Protocol):
    subscription_id: str
    program_tp: str
    availability_phase: str
    start_dt: object
    end_dt: object


def validate_subscriber_events(
    rows: list[dict[str, str]],
    customers: list[CustomerRecord],
    campaigns: list[CampaignRecord],
    plans: list[SubscriptionPlanRecord],
    experiment_adopters: dict[str, object],
    config: SubscriberGeneratorConfig,
) -> None:
    """Validate event output against the future-state subscription rules."""
    if not rows:
        raise ValueError("Subscriber event output is empty.")

    customers_by_id = {customer.customer_id: customer for customer in customers}
    campaigns_by_uuid = {campaign.campaign_uuid: campaign for campaign in campaigns}
    campaigns_by_cd = {campaign.campaign_cd: campaign for campaign in campaigns}
    valid_subscription_ids = {plan.subscription_id for plan in plans}

    _validate_required_columns(rows, config)
    _validate_event_ids(rows)
    _validate_subscriber_ids(rows)

    event_customer_ids = {row["customer_id"] for row in rows}
    unknown_customer_ids = event_customer_ids - set(customers_by_id)
    if unknown_customer_ids:
        raise ValueError(f"Events found for unknown customers: {unknown_customer_ids}")

    for customer_id in event_customer_ids:
        customer = customers_by_id[customer_id]
        if customer.subscription_history != config.ever_subscribed_value:
            raise ValueError(f"Subscriber event found for never-subscribed customer {customer_id}.")

    for row in rows:
        event_dt = parse_event_datetime(row["event_dt"], config)
        insert_dt = datetime.fromisoformat(row["insert_dt"].replace("Z", "+00:00"))
        _validate_insert_delay(row["event_id"], event_dt, insert_dt, config)
        _validate_amounts(row)
        if row["subscription_id"] not in valid_subscription_ids:
            raise ValueError(f"Unexpected subscription_id: {row['subscription_id']}")
        if row["pending_subscription_id"] and row["pending_subscription_id"] not in valid_subscription_ids:
            raise ValueError(f"Unexpected pending_subscription_id: {row['pending_subscription_id']}")
        if row["active_campaign_id"] and row["active_campaign_id"] not in campaigns_by_uuid:
            raise ValueError(f"Unknown active_campaign_id: {row['active_campaign_id']}")
        if row["pending_campaign_cd"] and row["pending_campaign_cd"] not in campaigns_by_cd:
            raise ValueError(f"Unknown pending_campaign_cd: {row['pending_campaign_cd']}")

    events_by_customer: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        events_by_customer.setdefault(row["customer_id"], []).append(row)

    final_rows: dict[str, dict[str, str]] = {}
    for customer_id, customer_events in events_by_customer.items():
        ordered_events = sorted(customer_events, key=lambda row: int(row["event_seq"]))
        validate_customer_event_sequence(
            ordered_events,
            customers_by_id[customer_id],
            campaigns_by_uuid,
            campaigns_by_cd,
            experiment_adopters,
            config,
        )
        final_rows[customer_id] = ordered_events[-1]

    _validate_customer_final_flags(final_rows, customers_by_id, config)
    _validate_population_targets(rows, customers, config)
    _validate_experiment_adopters(rows, experiment_adopters, config)
    _validate_dungeon_master_share(final_rows, config)


def _validate_required_columns(
    rows: list[dict[str, str]], config: SubscriberGeneratorConfig
) -> None:
    required_columns = set(config.columns)
    for row in rows:
        missing_columns = required_columns - set(row)
        if missing_columns:
            raise ValueError(f"Subscriber event row is missing: {missing_columns}")


def _validate_event_ids(rows: list[dict[str, str]]) -> None:
    event_ids = [row["event_id"] for row in rows]
    if len(event_ids) != len(set(event_ids)):
        raise ValueError("Event IDs must be unique.")
    for event_id in event_ids:
        uuid.UUID(event_id)


def _validate_subscriber_ids(rows: list[dict[str, str]]) -> None:
    customer_by_subscriber: dict[str, str] = {}
    for row in rows:
        customer_id = row["customer_id"]
        subscriber_id = row["subscriber_id"]
        uuid.UUID(subscriber_id)
        existing_customer_id = customer_by_subscriber.setdefault(subscriber_id, customer_id)
        if existing_customer_id != customer_id:
            raise ValueError(
                f"subscriber_id {subscriber_id} is shared by multiple customers."
            )


def _validate_insert_delay(
    event_id: str,
    event_dt: datetime,
    insert_dt: datetime,
    config: SubscriberGeneratorConfig,
) -> None:
    delay_ms = (
        insert_dt.astimezone(UTC_TZ) - event_dt.astimezone(UTC_TZ)
    ).total_seconds() * 1000
    min_delay_ms = float(config.insert_delay_rules["min_milliseconds"])
    max_delay_ms = float(config.insert_delay_rules["max_milliseconds"])
    if not min_delay_ms <= delay_ms <= max_delay_ms:
        raise ValueError(
            f"insert_dt delay for {event_id} must be between "
            f"{min_delay_ms:g} and {max_delay_ms:g} milliseconds."
        )


def _validate_amounts(row: dict[str, str]) -> None:
    gross = Decimal(row["gross_payment_amt"])
    discount = Decimal(row["discount_amt"])
    net = Decimal(row["net_payment_amt"])
    if gross < 0 or discount < 0 or net < 0:
        raise ValueError("Payment amounts cannot be negative.")
    if gross - discount != net:
        raise ValueError(f"gross - discount must equal net for event {row['event_id']}.")
    if discount > gross:
        raise ValueError("discount_amt cannot exceed gross_payment_amt.")


def validate_customer_event_sequence(
    customer_events: list[dict[str, str]],
    customer: CustomerRecord,
    campaigns_by_uuid: dict[str, CampaignRecord],
    campaigns_by_cd: dict[str, CampaignRecord],
    experiment_adopters: dict[str, object],
    config: SubscriberGeneratorConfig,
) -> None:
    """Validate one customer's event ordering and subscription state changes."""
    events = config.events
    statuses = config.subscription_statuses
    last_event_dt: datetime | None = None
    subscription_status = statuses["cancelled"]
    renewal_dt: datetime | None = None
    current_subscriber_id = ""
    prior_subscriber_ids: set[str] = set()
    used_campaign_codes: set[str] = set()
    cycle_campaign_types: set[str] = set()
    cycle_start_dt: datetime | None = None
    pending_cancellation_dt: datetime | None = None

    for expected_seq, row in enumerate(customer_events, start=1):
        event_nm = row["event_nm"]
        event_dt = parse_event_datetime(row["event_dt"], config)
        row_renewal_dt = (
            parse_event_datetime(row["renewal_dt"], config)
            if row["renewal_dt"]
            else None
        )

        if int(row["event_seq"]) != expected_seq:
            raise ValueError(f"Unexpected event_seq for customer {customer.customer_id}.")
        if last_event_dt is not None and event_dt < last_event_dt:
            raise ValueError(f"Events are out of order for customer {customer.customer_id}.")
        if event_nm not in set(events.values()):
            raise ValueError(f"Unexpected event_nm: {event_nm}")

        if row["pending_campaign_cd"] and event_nm == events["apply_campaign"]:
            campaign = campaigns_by_cd[row["pending_campaign_cd"]]
            if campaign.campaign_cd in used_campaign_codes:
                raise ValueError("Campaign code cannot be reused by the same customer.")
            used_campaign_codes.add(campaign.campaign_cd)
            if campaign.campaign_type in cycle_campaign_types:
                raise ValueError(
                    "A customer cannot apply the same campaign type twice "
                    "in one renewal window."
                )
            cycle_campaign_types.add(campaign.campaign_type)
        if row["active_campaign_id"]:
            active_campaign = campaigns_by_uuid[row["active_campaign_id"]]
            used_campaign_codes.add(active_campaign.campaign_cd)

        if event_nm == events["subscribe"]:
            if expected_seq != 1:
                raise ValueError("Subscribe must be the first event for a customer.")
            current_subscriber_id = row["subscriber_id"]
            prior_subscriber_ids.add(current_subscriber_id)
            subscription_status = statuses["subscribed"]
            renewal_dt = add_days_central(event_dt, config.membership_days, config)
            cycle_start_dt = event_dt
        elif event_nm == events["resubscribe"]:
            if subscription_status != statuses["cancelled"]:
                raise ValueError(
                    f"Resubscribe requires a prior cancellation for customer "
                    f"{customer.customer_id} at event_seq {expected_seq}."
                )
            if row["subscriber_id"] in prior_subscriber_ids:
                raise ValueError("Resubscribe must assign a new subscriber_id.")
            current_subscriber_id = row["subscriber_id"]
            prior_subscriber_ids.add(current_subscriber_id)
            subscription_status = statuses["subscribed"]
            renewal_dt = add_days_central(event_dt, config.membership_days, config)
            cycle_start_dt = event_dt
            cycle_campaign_types = set()
        elif event_nm == events["renew"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["subscribed"]:
                raise ValueError("Renew requires an active subscription.")
            if renewal_dt is None or event_dt != renewal_dt:
                raise ValueError("Renew must occur on the next renewal date.")
            subscription_status = statuses["subscribed"]
            renewal_dt = add_days_central(event_dt, config.membership_days, config)
            cycle_start_dt = event_dt
            cycle_campaign_types = set()
        elif event_nm == events["upgrade"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["subscribed"]:
                raise ValueError("Upgrade requires an active subscription.")
            if Decimal(row["gross_payment_amt"]) <= 0:
                raise ValueError("Upgrade must have a positive gross payment amount.")
        elif event_nm == events["downgrade"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["subscribed"]:
                raise ValueError("Downgrade requires an active subscription.")
            if not row["pending_subscription_id"]:
                raise ValueError("Downgrade must set pending_subscription_id.")
        elif event_nm == events["apply_campaign"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["subscribed"]:
                raise ValueError("Apply Campaign requires an active subscription.")
            if not row["pending_campaign_cd"]:
                raise ValueError("Apply Campaign must set pending_campaign_cd.")
            if any(
                Decimal(row[column]) != 0
                for column in ["gross_payment_amt", "discount_amt", "net_payment_amt"]
            ):
                raise ValueError("Apply Campaign must be a zero-payment event.")
        elif event_nm == events["cancellation_request"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["subscribed"]:
                raise ValueError("Cancellation Request requires an active subscription.")
            if renewal_dt is None:
                raise ValueError("Cancellation Request requires a renewal date.")
            cutoff_dt = renewal_dt - timedelta(hours=int(config.cancellation_rules["request_lead_hours"]))
            if event_dt > cutoff_dt:
                raise ValueError("Cancellation Request is too close to renewal.")
            subscription_status = statuses["cancellation_requested"]
            pending_cancellation_dt = renewal_dt
        elif event_nm == events["reverse_cancellation_request"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["cancellation_requested"]:
                raise ValueError("Reverse Cancellation Request requires a pending request.")
            if pending_cancellation_dt is None:
                raise ValueError("Reverse Cancellation Request requires a boundary.")
            min_gap = timedelta(
                hours=int(config.cancellation_reversal_rules["min_hours_before_boundary"])
            )
            if event_dt >= pending_cancellation_dt - min_gap:
                raise ValueError(
                    "Reverse Cancellation Request cannot occur within 24 hours of boundary."
                )
            subscription_status = statuses["subscribed"]
            pending_cancellation_dt = None
        elif event_nm == events["cancellation"]:
            _require_current_subscriber_id(row, current_subscriber_id)
            if subscription_status != statuses["cancellation_requested"]:
                raise ValueError("Cancellation requires an unreversed request.")
            if renewal_dt is None or event_dt != renewal_dt:
                raise ValueError("Cancellation must occur on the requested renewal date.")
            subscription_status = statuses["cancelled"]
            renewal_dt = None
            pending_cancellation_dt = None

        if event_nm in {events["subscribe"], events["renew"], events["resubscribe"]}:
            if row_renewal_dt is None or row_renewal_dt != renewal_dt:
                raise ValueError(f"{event_nm} must set renewal_dt to the next cycle.")
        elif event_nm in {
            events["upgrade"],
            events["downgrade"],
            events["apply_campaign"],
            events["cancellation_request"],
            events["reverse_cancellation_request"],
        }:
            if row_renewal_dt is None or row_renewal_dt != renewal_dt:
                raise ValueError(f"{event_nm} must keep the current renewal_dt.")
        elif event_nm == events["cancellation"] and row_renewal_dt is not None:
            raise ValueError("Cancellation must clear renewal_dt.")

        if row["subscription_id"] == "4":
            _validate_dungeon_master_access(row, customer.customer_id, experiment_adopters, config)

        last_event_dt = event_dt


def _validate_dungeon_master_access(
    row: dict[str, str],
    customer_id: str,
    experiment_adopters: dict[str, object],
    config: SubscriberGeneratorConfig,
) -> None:
    event_dt = parse_event_datetime(row["event_dt"], config).date()
    experiment_start = _parse_config_date(config.dungeon_master_rules["experiment_start"])
    experiment_end = _parse_config_date(config.dungeon_master_rules["experiment_end"])
    public_launch = _parse_config_date(config.dungeon_master_rules["public_launch"])
    if event_dt < experiment_start:
        raise ValueError("Dungeon Master cannot appear before experiment start.")
    if experiment_start <= event_dt <= experiment_end:
        if customer_id not in experiment_adopters:
            raise ValueError(
                "Only treatment adopters may enter Dungeon Master during experiment."
            )
    if event_dt < public_launch and customer_id not in experiment_adopters:
        raise ValueError("Dungeon Master before public launch requires experiment adoption.")


def _validate_customer_final_flags(
    final_rows: dict[str, dict[str, str]],
    customers_by_id: dict[str, CustomerRecord],
    config: SubscriberGeneratorConfig,
) -> None:
    statuses = config.subscription_statuses
    for customer_id, row in final_rows.items():
        customer = customers_by_id[customer_id]
        if customer.membership == config.paid_membership:
            if row["subscription_status"] != statuses["subscribed"] or not row["renewal_dt"]:
                raise ValueError(f"Paid customer {customer_id} must end subscribed.")
        else:
            if row["subscription_status"] != statuses["cancelled"]:
                raise ValueError(f"Non-paid ever-subscriber {customer_id} must end cancelled.")


def _validate_population_targets(
    rows: list[dict[str, str]],
    customers: list[CustomerRecord],
    config: SubscriberGeneratorConfig,
) -> None:
    event_starts = [
        row
        for row in rows
        if row["event_nm"] in {config.events["subscribe"], config.events["resubscribe"]}
    ]
    checkpoints = [
        (
            _parse_config_date(config.population_targets["initial_checkpoint"]),
            float(config.population_targets["initial_share"]),
        ),
        (
            _parse_config_date(config.population_targets["pre_experiment_checkpoint"]),
            float(config.population_targets["pre_experiment_share"]),
        ),
        (
            _parse_config_date(config.population_targets["final_checkpoint"]),
            float(config.population_targets["final_share"]),
        ),
    ]
    tolerance = float(config.population_targets["tolerance_points"])
    for checkpoint_dt, target_share in checkpoints:
        denominator = sum(1 for customer in customers if customer.join_dt <= checkpoint_dt)
        ever_customer_ids = {
            row["customer_id"]
            for row in event_starts
            if parse_event_datetime(row["event_dt"], config).date() <= checkpoint_dt
        }
        actual_share = len(ever_customer_ids) / denominator if denominator else 0
        if abs(actual_share - target_share) > tolerance:
            raise ValueError(
                f"Ever-subscribed share at {checkpoint_dt} expected {target_share:.2%} "
                f"+/- {tolerance:.2%}; found {actual_share:.2%}."
            )


def _validate_experiment_adopters(
    rows: list[dict[str, str]],
    experiment_adopters: dict[str, object],
    config: SubscriberGeneratorConfig,
) -> None:
    adopter_count = len(experiment_adopters)
    min_count = int(config.experiment_rules["min_adopter_count"])
    max_count = int(config.experiment_rules["max_adopter_count"])
    if not min_count <= adopter_count <= max_count:
        raise ValueError(
            f"Experiment adopter count must be between {min_count} and {max_count}; "
            f"found {adopter_count}."
        )
    dm_experiment_customers = {
        row["customer_id"]
        for row in rows
        if row["subscription_id"] == "4"
        and _parse_config_date(config.dungeon_master_rules["experiment_start"])
        <= parse_event_datetime(row["event_dt"], config).date()
        <= _parse_config_date(config.dungeon_master_rules["experiment_end"])
    }
    missing = set(experiment_adopters) - dm_experiment_customers
    if missing:
        raise ValueError(
            f"Experiment adopters missing Dungeon Master events: {sorted(missing)[:5]}"
        )


def _validate_dungeon_master_share(
    final_rows: dict[str, dict[str, str]], config: SubscriberGeneratorConfig
) -> None:
    active_rows = [
        row
        for row in final_rows.values()
        if row["subscription_status"] == config.subscription_statuses["subscribed"]
    ]
    if not active_rows:
        return
    dm_share = sum(1 for row in active_rows if row["subscription_id"] == "4") / len(active_rows)
    if dm_share > float(config.dungeon_master_rules["end_active_share"]) + 0.01:
        raise ValueError(f"Dungeon Master active share exceeds approved maximum: {dm_share:.2%}.")


def _require_current_subscriber_id(row: dict[str, str], current_subscriber_id: str) -> None:
    if row["subscriber_id"] != current_subscriber_id:
        raise ValueError(
            f"{row['event_nm']} for customer {row['customer_id']} must keep "
            "the active subscriber_id."
        )


def parse_event_datetime(value: str, config: SubscriberGeneratorConfig) -> datetime:
    """Parse an ISO event timestamp into the configured local timezone."""
    return datetime.fromisoformat(value).astimezone(config.central_tz)


def add_days_central(
    value: datetime, days: int, config: SubscriberGeneratorConfig
) -> datetime:
    """Add calendar days and normalize the result back to local timezone."""
    return (value + timedelta(days=days)).astimezone(UTC_TZ).astimezone(config.central_tz)


def _parse_config_date(value: object):
    return datetime.strptime(str(value), "%Y-%m-%d").date()
