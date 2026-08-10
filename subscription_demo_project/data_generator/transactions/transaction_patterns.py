"""Customer transaction pattern assignment and timestamp generation."""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from typing import Protocol

from data_generator.shared.config import TransactionGeneratorConfig


class CustomerRecord(Protocol):
    """Customer fields required to place transactions in active windows."""

    customer_id: str
    join_dt: date
    last_login_dt: date


def build_customer_patterns(
    customers: list[CustomerRecord],
    config: TransactionGeneratorConfig,
    rng: random.Random,
) -> dict[str, str]:
    """Assign exact pattern labels to customers who receive organic transactions."""
    labels = list(config.pattern_rates)
    remaining_count = len(customers)
    pattern_labels: list[str] = []

    for label in labels[:-1]:
        label_count = round(len(customers) * config.pattern_rates[label])
        pattern_labels.extend([label] * label_count)
        remaining_count -= label_count
    pattern_labels.extend([labels[-1]] * remaining_count)

    rng.shuffle(pattern_labels)
    return {
        customer.customer_id: pattern
        for customer, pattern in zip(customers, pattern_labels)
    }


def build_order_datetimes(
    customer: CustomerRecord,
    pattern: str,
    count: int,
    config: TransactionGeneratorConfig,
    rng: random.Random,
) -> list[datetime]:
    """Build Central Time order timestamps for one customer's pattern."""
    if count <= 0:
        return []
    if customer.join_dt > customer.last_login_dt:
        raise ValueError(
            f"Customer {customer.customer_id} has join_dt after last_login_dt."
        )

    if pattern == "Steady":
        dates = _steady_dates(customer.join_dt, customer.last_login_dt, count, config, rng)
    elif pattern == "Seasonal":
        dates = _seasonal_dates(customer.join_dt, customer.last_login_dt, count, config, rng)
    elif pattern == "Erratic":
        dates = _erratic_dates(customer.join_dt, customer.last_login_dt, count, rng)
    else:
        raise ValueError(f"Unexpected transaction pattern: {pattern}")

    return sorted(_random_datetime_on_date(day, config, rng) for day in dates)


def _steady_dates(
    start_dt: date,
    end_dt: date,
    count: int,
    config: TransactionGeneratorConfig,
    rng: random.Random,
) -> list[date]:
    total_days = (end_dt - start_dt).days + 1
    if count == 1:
        return [_date_from_offset(start_dt, rng.randint(0, total_days - 1))]

    desired_spacing = max(1.0, total_days / count)
    cadence_days = list(config.steady_cadence_days.values())
    nearest_cadence = min(
        cadence_days,
        key=lambda cadence: abs(float(cadence) - desired_spacing),
    )
    spacing = min(desired_spacing, float(nearest_cadence))
    jitter_window = min(max(spacing * 0.2, 0.0), 3.0)
    first_offset = rng.uniform(0, min(spacing, max(total_days - 1, 0)))

    dates = []
    for index in range(count):
        ideal_offset = first_offset + (index * spacing)
        jitter = rng.uniform(-jitter_window, jitter_window)
        offset = int(round(ideal_offset + jitter))
        offset = max(0, min(offset, total_days - 1))
        dates.append(_date_from_offset(start_dt, offset))
    return dates


def _seasonal_dates(
    start_dt: date,
    end_dt: date,
    count: int,
    config: TransactionGeneratorConfig,
    rng: random.Random,
) -> list[date]:
    eligible_seasons = {
        season: months
        for season, months in config.seasons.items()
        if _has_month_in_range(start_dt, end_dt, set(months))
    }
    if not eligible_seasons:
        return _random_dates(start_dt, end_dt, count, rng)

    season = rng.choice(list(eligible_seasons))
    season_months = set(eligible_seasons[season])
    eligible_dates = [
        start_dt + timedelta(days=day_offset)
        for day_offset in range((end_dt - start_dt).days + 1)
        if (start_dt + timedelta(days=day_offset)).month in season_months
    ]
    return [rng.choice(eligible_dates) for _ in range(count)]


def _erratic_dates(
    start_dt: date,
    end_dt: date,
    count: int,
    rng: random.Random,
) -> list[date]:
    total_days = (end_dt - start_dt).days + 1
    if count == 1:
        return [_date_from_offset(start_dt, rng.randint(0, total_days - 1))]

    cluster_count = rng.randint(1, min(6, count))
    cluster_centers = [rng.randint(0, total_days - 1) for _ in range(cluster_count)]
    cluster_width = max(2, total_days // 35)
    dates = []
    for _ in range(count):
        if rng.random() < 0.25:
            offset = rng.randint(0, total_days - 1)
        else:
            center = rng.choice(cluster_centers)
            offset = int(round(rng.gauss(center, cluster_width)))
            offset = max(0, min(offset, total_days - 1))
        dates.append(_date_from_offset(start_dt, offset))
    return dates


def _random_dates(
    start_dt: date,
    end_dt: date,
    count: int,
    rng: random.Random,
) -> list[date]:
    total_days = (end_dt - start_dt).days + 1
    return [
        _date_from_offset(start_dt, rng.randint(0, total_days - 1))
        for _ in range(count)
    ]


def _date_from_offset(start_dt: date, offset_days: int) -> date:
    return start_dt + timedelta(days=offset_days)


def _has_month_in_range(start_dt: date, end_dt: date, months: set[int]) -> bool:
    cursor = date(start_dt.year, start_dt.month, 1)
    while cursor <= end_dt:
        if cursor.month in months:
            month_end = _month_end(cursor)
            if month_end >= start_dt and cursor <= end_dt:
                return True
        cursor = _next_month(cursor)
    return False


def _month_end(value: date) -> date:
    return _next_month(value) - timedelta(days=1)


def _next_month(value: date) -> date:
    if value.month == 12:
        return date(value.year + 1, 1, 1)
    return date(value.year, value.month + 1, 1)


def _random_datetime_on_date(
    order_date: date,
    config: TransactionGeneratorConfig,
    rng: random.Random,
) -> datetime:
    start_time = config.order_time_window["start"]
    end_time = config.order_time_window["end"]
    start_ms = _time_to_milliseconds(start_time)
    end_ms = _time_to_milliseconds(end_time)
    if start_ms > end_ms:
        raise ValueError("order_time_window start must be before end.")

    offset_ms = rng.randint(0, end_ms - start_ms)
    midnight = datetime.combine(order_date, time(0), tzinfo=config.central_tz)
    return midnight + timedelta(milliseconds=start_ms + offset_ms)


def _time_to_milliseconds(value: time) -> int:
    return (
        ((value.hour * 60 + value.minute) * 60 + value.second) * 1000
        + value.microsecond // 1000
    )
