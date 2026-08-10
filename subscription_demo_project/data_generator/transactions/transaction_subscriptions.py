"""Subscription state and subscription-charge helpers for transactions."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from data_generator.shared.config import TransactionGeneratorConfig


@dataclass(frozen=True)
class SubscriptionState:
    """Subscription state at a transaction timestamp."""

    subscription_status: str
    subscription_id: str = ""


@dataclass(frozen=True)
class SubscriptionHistory:
    """Sorted subscription state changes for one customer."""

    effective_dttms: list[datetime]
    states: list[SubscriptionState]


@dataclass(frozen=True)
class PaidSubscriptionEvent:
    """Subscriber event that must be mirrored as a transaction."""

    event_id: str
    customer_id: str
    event_nm: str
    event_dt: datetime
    subscription_id: str
    gross_payment_amt: Decimal
    discount_amt: Decimal
    net_payment_amt: Decimal
    subscription_status: str


@dataclass(frozen=True)
class SubscriptionLookup:
    """Lookup object for subscription state at arbitrary transaction times."""

    histories_by_customer: dict[str, SubscriptionHistory]
    default_status: str

    def state_at(self, customer_id: str, order_dt: datetime) -> SubscriptionState:
        """Return the latest known subscription state at order_dt."""
        history = self.histories_by_customer.get(customer_id)
        if history is None:
            return SubscriptionState(self.default_status)

        position = bisect_right(history.effective_dttms, order_dt) - 1
        if position < 0:
            return SubscriptionState(self.default_status)
        return history.states[position]


def build_subscription_lookup(
    subscriber_rows: list[dict[str, str]],
    config: TransactionGeneratorConfig,
) -> SubscriptionLookup:
    """Build subscription histories from subscriber event rows."""
    events_by_customer: dict[str, list[dict[str, str]]] = {}
    for row in subscriber_rows:
        events_by_customer.setdefault(row["customer_id"], []).append(row)

    histories_by_customer: dict[str, SubscriptionHistory] = {}
    cancelled_status = config.subscription_statuses["cancelled"]

    for customer_id, rows in events_by_customer.items():
        sorted_rows = sorted(
            rows,
            key=lambda row: parse_subscriber_datetime(row["event_dt"], config),
        )
        effective_dttms = []
        states = []
        for row in sorted_rows:
            event_dt = parse_subscriber_datetime(row["event_dt"], config)
            subscription_status = row["subscription_status"]
            subscription_id = (
                "" if subscription_status == cancelled_status else row["subscription_id"]
            )
            effective_dttms.append(event_dt)
            states.append(SubscriptionState(subscription_status, subscription_id))

        histories_by_customer[customer_id] = SubscriptionHistory(
            effective_dttms=effective_dttms,
            states=states,
        )

    return SubscriptionLookup(
        histories_by_customer=histories_by_customer,
        default_status=config.subscription_statuses["not_subscribed"],
    )


def paid_subscription_events(
    subscriber_rows: list[dict[str, str]],
    config: TransactionGeneratorConfig,
) -> list[PaidSubscriptionEvent]:
    """Return subscriber events with a positive gross payment amount."""
    events = []
    for row in subscriber_rows:
        gross_payment_amt = Decimal(row["gross_payment_amt"])
        if gross_payment_amt <= 0:
            continue
        events.append(
            PaidSubscriptionEvent(
                event_id=row["event_id"],
                customer_id=row["customer_id"],
                event_nm=row["event_nm"],
                event_dt=parse_subscriber_datetime(row["event_dt"], config),
                subscription_id=row["subscription_id"],
                gross_payment_amt=gross_payment_amt,
                discount_amt=Decimal(row["discount_amt"]),
                net_payment_amt=Decimal(row["net_payment_amt"]),
                subscription_status=row["subscription_status"],
            )
        )
    return events


def parse_subscriber_datetime(
    value: str,
    config: TransactionGeneratorConfig,
) -> datetime:
    """Parse a subscriber event timestamp into the configured local timezone."""
    return datetime.fromisoformat(value).astimezone(config.central_tz)
