"""Generate a deterministic customer table for the subscription demo."""

from __future__ import annotations

import argparse
import csv
import random
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from data_generator.shared.config import load_customer_config


CONFIG = load_customer_config()
EVER_SUBSCRIBED = "Ever Subscribed"
NEVER_SUBSCRIBED = "Never Subscribed"


@dataclass(frozen=True)
class CustomerProfile:
    membership: str
    platform: str
    payer_segment: str


def random_date(start_dt: date, end_dt: date, rng: random.Random) -> date:
    """Return a random date from the inclusive date range."""
    if start_dt > end_dt:
        raise ValueError(f"start_dt {start_dt} must be on or before end_dt {end_dt}")

    days_between = (end_dt - start_dt).days
    return start_dt + timedelta(days=rng.randint(0, days_between))


def format_date(value: date) -> str:
    """Format dates like the example table: M/D/YYYY."""
    return f"{value.month}/{value.day}/{value.year}"


def build_exact_counts(count: int, rates: dict[str, float]) -> dict[str, int]:
    """Build exact label counts from rates, assigning rounding drift to the last label."""
    labels = list(rates)
    counts: dict[str, int] = {}
    remaining_count = count

    for label in labels[:-1]:
        label_count = round(count * rates[label])
        counts[label] = label_count
        remaining_count -= label_count

    counts[labels[-1]] = remaining_count
    return counts


def expand_counts(counts: dict[str, int], rng: random.Random) -> list[str]:
    """Expand exact label counts into a shuffled label list."""
    labels = [
        label
        for label, label_count in counts.items()
        for _ in range(label_count)
    ]
    rng.shuffle(labels)
    return labels


def subtract_counts(
    total_counts: dict[str, int], partial_counts: dict[str, int], label: str
) -> dict[str, int]:
    """Subtract one exact count mapping from another."""
    remaining_counts = {
        item: total_counts.get(item, 0) - partial_counts.get(item, 0)
        for item in total_counts
    }
    negative_counts = {
        item: count for item, count in remaining_counts.items() if count < 0
    }
    if negative_counts:
        raise ValueError(f"{label} counts exceed total counts: {negative_counts}")
    return remaining_counts


def build_customer_ids(count: int, rng: random.Random) -> list[str]:
    """Build unique numeric-only 8-digit customer IDs."""
    customer_ids = rng.sample(
        range(CONFIG.min_customer_id, CONFIG.max_customer_id + 1), count
    )
    return [str(customer_id) for customer_id in customer_ids]


def build_statuses(count: int, rng: random.Random) -> list[str]:
    """Build exact active/inactive labels for the requested population size."""
    status_rates = {
        CONFIG.statuses["active"]: CONFIG.active_rate,
        CONFIG.statuses["inactive"]: 1 - CONFIG.active_rate,
    }
    return expand_counts(build_exact_counts(count, status_rates), rng)


def build_customer_profiles(count: int, rng: random.Random) -> list[CustomerProfile]:
    """Build membership, platform, and payer segment as one coherent profile."""
    paid_count = round(count * CONFIG.paid_rate)

    total_platform_counts = build_exact_counts(count, CONFIG.platform_rates)
    paid_platform_counts = build_exact_counts(
        paid_count, CONFIG.paid_platform_rates
    )
    free_platform_counts = subtract_counts(
        total_platform_counts, paid_platform_counts, "Paid platform"
    )

    total_segment_counts = build_exact_counts(count, CONFIG.payer_segment_rates)
    paid_segment_counts = build_exact_counts(
        paid_count, CONFIG.paid_payer_segment_rates
    )
    free_segment_counts = subtract_counts(
        total_segment_counts, paid_segment_counts, "Paid payer segment"
    )

    paid_profiles = _pair_profiles(
        CONFIG.memberships["paid"],
        expand_counts(paid_platform_counts, rng),
        expand_counts(paid_segment_counts, rng),
    )
    free_profiles = _pair_profiles(
        CONFIG.memberships["free"],
        expand_counts(free_platform_counts, rng),
        expand_counts(free_segment_counts, rng),
    )

    profiles = paid_profiles + free_profiles
    rng.shuffle(profiles)
    return profiles


def _pair_profiles(
    membership: str, platforms: list[str], payer_segments: list[str]
) -> list[CustomerProfile]:
    if len(platforms) != len(payer_segments):
        raise ValueError("Platform and payer segment counts must match.")
    return [
        CustomerProfile(
            membership=membership,
            platform=platform,
            payer_segment=payer_segment,
        )
        for platform, payer_segment in zip(platforms, payer_segments)
    ]


def build_subscription_histories(
    profiles: list[CustomerProfile], join_dates: list[date], rng: random.Random
) -> list[str]:
    """Mark lifetime subscription history while keeping Paid as active subscribers."""
    paid_indexes = [
        index
        for index, profile in enumerate(profiles)
        if profile.membership == CONFIG.memberships["paid"]
    ]
    ever_subscribed_count = round(len(profiles) * CONFIG.ever_subscribed_rate)
    additional_ever_count = ever_subscribed_count - len(paid_indexes)
    if additional_ever_count < 0:
        raise ValueError("Paid profiles exceed requested ever-subscribed count.")

    latest_completed_subscription_join_dt = CONFIG.as_of_dt - timedelta(days=30)
    free_indexes = [
        index
        for index, profile in enumerate(profiles)
        if profile.membership != CONFIG.memberships["paid"]
        and join_dates[index] <= latest_completed_subscription_join_dt
    ]
    if additional_ever_count > len(free_indexes):
        raise ValueError("Not enough free customers can complete a subscription episode.")
    additional_ever_indexes = set(rng.sample(free_indexes, additional_ever_count))
    paid_index_set = set(paid_indexes)

    return [
        EVER_SUBSCRIBED
        if index in paid_index_set or index in additional_ever_indexes
        else NEVER_SUBSCRIBED
        for index in range(len(profiles))
    ]


def build_join_dates(
    statuses: Iterable[str],
    rng: random.Random,
    start_dt: date,
    as_of_dt: date,
) -> list[date]:
    """Build join dates that allow each row's later login date to match status."""
    active_cutoff_dt = as_of_dt - timedelta(days=CONFIG.active_login_days)
    inactive_latest_join_dt = active_cutoff_dt - timedelta(days=1)

    join_dates = []
    for status in statuses:
        latest_join_dt = (
            as_of_dt
            if status == CONFIG.statuses["active"]
            else inactive_latest_join_dt
        )
        join_dates.append(random_date(start_dt, latest_join_dt, rng))

    return join_dates


def build_last_login_dates(
    statuses: Iterable[str],
    join_dates: Iterable[date],
    rng: random.Random,
    as_of_dt: date,
) -> list[date]:
    """Build last-login dates where status is determined by the active cutoff."""
    active_cutoff_dt = as_of_dt - timedelta(days=CONFIG.active_login_days)
    inactive_latest_login_dt = active_cutoff_dt - timedelta(days=1)

    last_login_dates = []
    for status, join_dt in zip(statuses, join_dates):
        if status == CONFIG.statuses["active"]:
            earliest_login_dt = max(join_dt, active_cutoff_dt)
            last_login_dates.append(random_date(earliest_login_dt, as_of_dt, rng))
        elif status == CONFIG.statuses["inactive"]:
            last_login_dates.append(random_date(join_dt, inactive_latest_login_dt, rng))
        else:
            raise ValueError(f"Unexpected status: {status}")

    return last_login_dates


def assemble_customers(
    customer_ids: Iterable[str],
    statuses: Iterable[str],
    profiles: Iterable[CustomerProfile],
    subscription_histories: Iterable[str],
    join_dates: Iterable[date],
    last_login_dates: Iterable[date],
    as_of_dt: date,
) -> list[dict[str, str]]:
    """Combine generated columns into customer rows."""
    rows = []
    for customer_id, status, profile, subscription_history, join_dt, last_login_dt in zip(
        customer_ids,
        statuses,
        profiles,
        subscription_histories,
        join_dates,
        last_login_dates,
    ):
        rows.append(
            {
                "customer_id": customer_id,
                "status": status,
                "membership": profile.membership,
                "subscription_history": subscription_history,
                "platform": profile.platform,
                "payer_segment": profile.payer_segment,
                "join_dt": format_date(join_dt),
                "last_login_dt": format_date(last_login_dt),
                "last_update": format_date(as_of_dt),
            }
        )

    return rows


def build_customers(
    count: int | None = None,
    seed: int | None = None,
    start_dt: date | None = None,
    as_of_dt: date | None = None,
) -> list[dict[str, str]]:
    """Build the full customer table in sequence."""
    count = CONFIG.count if count is None else count
    rng = random.Random(CONFIG.seed if seed is None else seed)
    start_dt = CONFIG.start_dt if start_dt is None else start_dt
    as_of_dt = CONFIG.as_of_dt if as_of_dt is None else as_of_dt

    customer_ids = build_customer_ids(count, rng)
    statuses = build_statuses(count, rng)
    profiles = build_customer_profiles(count, rng)
    join_dates = build_join_dates(statuses, rng, start_dt, as_of_dt)
    subscription_histories = build_subscription_histories(profiles, join_dates, rng)
    last_login_dates = build_last_login_dates(statuses, join_dates, rng, as_of_dt)
    customers = assemble_customers(
        customer_ids,
        statuses,
        profiles,
        subscription_histories,
        join_dates,
        last_login_dates,
        as_of_dt=as_of_dt,
    )
    validate_customers(customers, as_of_dt=as_of_dt)
    return customers


def validate_customers(
    customers: list[dict[str, str]],
    as_of_dt: date | None = None,
) -> None:
    """Validate the generated table against the requested business rules."""
    as_of_dt = CONFIG.as_of_dt if as_of_dt is None else as_of_dt
    customer_count = len(customers)
    paid_count = round(customer_count * CONFIG.paid_rate)
    active_cutoff_dt = as_of_dt - timedelta(days=CONFIG.active_login_days)

    customer_ids = [row["customer_id"] for row in customers]
    statuses = [row["status"] for row in customers]
    memberships = [row["membership"] for row in customers]
    subscription_histories = [row["subscription_history"] for row in customers]
    platforms = [row["platform"] for row in customers]
    payer_segments = [row["payer_segment"] for row in customers]

    if len(customer_ids) != len(set(customer_ids)):
        raise ValueError("Customer IDs must be unique.")
    if any(
        not customer_id.isdigit() or len(customer_id) != 8
        for customer_id in customer_ids
    ):
        raise ValueError("Customer IDs must be numeric-only and 8 digits long.")

    _validate_label_counts(
        statuses,
        build_exact_counts(
            customer_count,
            {
                CONFIG.statuses["active"]: CONFIG.active_rate,
                CONFIG.statuses["inactive"]: 1 - CONFIG.active_rate,
            },
        ),
        "customer status",
    )
    _validate_label_counts(
        memberships,
        {
            CONFIG.memberships["paid"]: paid_count,
            CONFIG.memberships["free"]: customer_count - paid_count,
        },
        "membership",
    )
    _validate_label_counts(
        platforms,
        build_exact_counts(customer_count, CONFIG.platform_rates),
        "platform",
    )
    _validate_label_counts(
        payer_segments,
        build_exact_counts(customer_count, CONFIG.payer_segment_rates),
        "payer segment",
    )
    _validate_paid_mix(customers, paid_count)
    _validate_subscription_history(customers, customer_count, paid_count)

    for row in customers:
        last_login_dt = parse_formatted_date(row["last_login_dt"])
        expected_status = (
            CONFIG.statuses["active"]
            if last_login_dt >= active_cutoff_dt
            else CONFIG.statuses["inactive"]
        )
        if row["status"] != expected_status:
            raise ValueError(
                f"Customer {row['customer_id']} has status {row['status']} "
                f"but last_login_dt {row['last_login_dt']} implies {expected_status}."
            )


def _validate_label_counts(
    values: list[str], expected_counts: dict[str, int], label: str
) -> None:
    for value, expected_count in expected_counts.items():
        if values.count(value) != expected_count:
            raise ValueError(f"{label} count for {value} does not match config.")


def _validate_paid_mix(customers: list[dict[str, str]], paid_count: int) -> None:
    paid_customers = [
        row for row in customers if row["membership"] == CONFIG.memberships["paid"]
    ]
    if len(paid_customers) != paid_count:
        raise ValueError("Paid customer count does not match requested rate.")

    no_spend = CONFIG.payer_segments["no_spend"]
    if any(row["payer_segment"] == no_spend for row in paid_customers):
        raise ValueError("No Spend customers cannot be Paid.")

    _validate_label_counts(
        [row["platform"] for row in paid_customers],
        build_exact_counts(paid_count, CONFIG.paid_platform_rates),
        "paid platform",
    )
    _validate_label_counts(
        [row["payer_segment"] for row in paid_customers],
        build_exact_counts(paid_count, CONFIG.paid_payer_segment_rates),
        "paid payer segment",
    )


def _validate_subscription_history(
    customers: list[dict[str, str]], customer_count: int, paid_count: int
) -> None:
    """Validate current active subscriber and lifetime subscriber markers."""
    ever_subscribed_count = round(customer_count * CONFIG.ever_subscribed_rate)
    histories = [row["subscription_history"] for row in customers]
    _validate_label_counts(
        histories,
        {
            EVER_SUBSCRIBED: ever_subscribed_count,
            NEVER_SUBSCRIBED: customer_count - ever_subscribed_count,
        },
        "subscription history",
    )

    paid_ever_count = sum(
        1
        for row in customers
        if row["membership"] == CONFIG.memberships["paid"]
        and row["subscription_history"] == EVER_SUBSCRIBED
    )
    if paid_ever_count != paid_count:
        raise ValueError("Every Paid customer must be marked Ever Subscribed.")


def parse_formatted_date(value: str) -> date:
    """Parse dates written by format_date."""
    month, day, year = (int(part) for part in value.split("/"))
    return date(year, month, day)


def write_customers_csv(customers: list[dict[str, str]], output_path: Path) -> None:
    """Write customers to a CSV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=CONFIG.columns)
        writer.writeheader()
        writer.writerows(customers)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate demo customer data.")
    parser.add_argument("--count", type=int, default=CONFIG.count)
    parser.add_argument("--seed", type=int, default=CONFIG.seed)
    parser.add_argument("--output", type=Path, default=CONFIG.output_path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    customers = build_customers(count=args.count, seed=args.seed)
    write_customers_csv(customers, args.output)
    print(f"Wrote {len(customers):,} customers to {args.output}")


if __name__ == "__main__":
    main()
