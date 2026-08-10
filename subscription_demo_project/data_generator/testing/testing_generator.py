"""Generate experiment and testing fixtures for the subscription demo."""

from __future__ import annotations

import argparse
import csv
import random
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from data_generator.testing.testing_validation import validate_testing_assets


PROJECT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = Path(__file__).with_name("testing_generation.yml")


def load_config(config_path: Path) -> dict[str, Any]:
    """Load testing-generation settings from YAML."""
    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict) or "testing_generation" not in config:
        raise ValueError("testing_generation.yml must contain testing_generation.")
    return config


def project_path(value: str) -> Path:
    """Resolve a config path relative to the project directory."""
    path = Path(str(value))
    if path.is_absolute():
        return path
    return PROJECT_DIR / path


def build_experiment_log(
    customers: list[dict[str, str]], settings: dict[str, Any]
) -> list[dict[str, str]]:
    """Build the Dungeon Master experiment assignment log."""
    experiment_config = settings["experiment"]
    rng = random.Random(int(settings["seed"]) + 303)
    namespace_uuid = uuid.UUID(settings["uuid_namespace"])
    test_start = parse_iso_date(experiment_config["test_start"])
    test_end = parse_iso_date(experiment_config["test_end"])
    ever_subscribed_value = settings["customer_subscription_history"]["ever"]

    eligible_customers = [
        customer
        for customer in customers
        if customer_overlaps_window(customer, test_start, test_end)
    ]
    ever_subscribed_customers = [
        customer
        for customer in eligible_customers
        if customer.get("subscription_history") == ever_subscribed_value
    ]

    eligible_arm = str(experiment_config["eligible_arm"])
    not_allowed_arm = str(experiment_config["not_allowed_arm"])
    target_subscribed_count = int(experiment_config["target_subscribed_count"])
    conversion_rate = float(experiment_config["eligible_conversion_rate"])
    eligible_count = round(target_subscribed_count / conversion_rate)
    not_allowed_count = eligible_count * int(
        experiment_config["not_allowed_ratio_to_eligible"]
    )
    if eligible_count > len(ever_subscribed_customers):
        raise ValueError("Not enough ever-subscribed customers for experiment treatment arm.")

    treatment_customers = rng.sample(ever_subscribed_customers, eligible_count)
    treatment_ids = {customer["customer_id"] for customer in treatment_customers}
    control_pool = [
        customer
        for customer in eligible_customers
        if customer["customer_id"] not in treatment_ids
    ]
    if not_allowed_count > len(control_pool):
        raise ValueError("Not enough eligible customers for experiment control arm.")

    customers_by_arm: dict[str, list[dict[str, str]]] = {
        eligible_arm: treatment_customers,
        not_allowed_arm: rng.sample(control_pool, not_allowed_count),
    }
    converter_count = round(len(customers_by_arm[eligible_arm]) * conversion_rate)
    converter_ids = {
        customer["customer_id"]
        for customer in rng.sample(customers_by_arm[eligible_arm], converter_count)
    }

    rows = []
    for arm, arm_customers in customers_by_arm.items():
        exposure_rate = float(experiment_config["exposure_rates"][arm])
        for customer in arm_customers:
            customer_id = customer["customer_id"]
            join_dt = parse_output_date(customer["join_dt"], settings)
            last_login_dt = parse_output_date(customer["last_login_dt"], settings)
            if join_dt is None or last_login_dt is None:
                raise ValueError("Customer join_dt and last_login_dt are required.")

            assignment_start = max(join_dt, test_start)
            assignment_end = min(last_login_dt, test_end)
            assigned_dt = random_date(assignment_start, assignment_end, rng)
            last_experiment_dt = min(last_login_dt, test_end)
            must_convert = customer_id in converter_ids
            is_exposed = must_convert or rng.random() < exposure_rate

            exposed_dt = None
            subscribed_dt = None
            if is_exposed:
                exposed_dt = random_date(assigned_dt, last_experiment_dt, rng)
            if must_convert:
                if exposed_dt is None:
                    raise ValueError("Experiment converters must be exposed.")
                subscribed_dt = random_date(exposed_dt, last_experiment_dt, rng)

            rows.append(
                {
                    "experiment_cust_uuid": deterministic_uuid(
                        namespace_uuid,
                        "experiment_log",
                        experiment_config["experiment_nm"],
                        customer_id,
                    ),
                    "experiment_nm": str(experiment_config["experiment_nm"]),
                    "experiment_arm": arm,
                    "customer_id": customer_id,
                    "assigned_dt": format_date_iso(assigned_dt),
                    "exposed_dt": format_nullable_date(exposed_dt, settings),
                    "subscribed_dt": format_nullable_date(subscribed_dt, settings),
                }
            )

    rows.sort(
        key=lambda row: (
            parse_output_date(row["assigned_dt"], settings),
            row["customer_id"],
        )
    )
    return rows


def read_csv(input_path: Path) -> list[dict[str, str]]:
    """Read a CSV file into dictionaries."""
    with input_path.open("r", newline="", encoding="utf-8") as input_file:
        return list(csv.DictReader(input_file))


def write_csv(rows: list[dict[str, str]], columns: list[str], output_path: Path) -> None:
    """Write rows to a CSV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def random_date(start_dt: date, end_dt: date, rng: random.Random) -> date:
    """Return a random date from an inclusive date range."""
    if start_dt > end_dt:
        raise ValueError(f"start_dt {start_dt} must be on or before end_dt {end_dt}.")
    return start_dt + timedelta(days=rng.randint(0, (end_dt - start_dt).days))


def customer_overlaps_window(
    customer: dict[str, str], test_start: date, test_end: date
) -> bool:
    """Return whether a customer existed during the experiment window."""
    join_dt = parse_date(customer["join_dt"])
    last_login_dt = parse_date(customer["last_login_dt"])
    return join_dt <= test_end and last_login_dt >= test_start


def deterministic_uuid(namespace_uuid: uuid.UUID, *parts: str) -> str:
    """Build a stable UUID from business-key parts."""
    return str(uuid.uuid5(namespace_uuid, ":".join(str(part) for part in parts)))


def parse_output_date(value: str, settings: dict[str, Any]) -> date | None:
    """Parse an output date, respecting the configured NULL literal."""
    if value == settings["null_value"]:
        return None
    return parse_date(value)


def parse_date(value: str) -> date:
    """Parse ISO dates or M/D/YYYY customer dates."""
    if "-" in value:
        return parse_iso_date(value)
    month, day, year = (int(part) for part in value.split("/"))
    return date(year, month, day)


def parse_iso_date(value: str) -> date:
    """Parse ISO config dates."""
    return date.fromisoformat(str(value))


def format_date_iso(value: date) -> str:
    """Format testing dates as ISO YYYY-MM-DD values."""
    return value.isoformat()


def format_nullable_date(value: date | None, settings: dict[str, Any]) -> str:
    """Format nullable dates for CSV output."""
    if value is None:
        return settings["null_value"]
    return format_date_iso(value)


def generate_testing_assets(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, int]:
    """Generate and write testing assets."""
    config = load_config(config_path)
    settings = config["testing_generation"]
    paths = settings["paths"]
    customers = read_csv(project_path(paths["customers"]))
    experiment_log = build_experiment_log(customers, settings)

    validate_testing_assets(
        experiment_log=experiment_log,
        customers=customers,
        config=config,
    )

    write_csv(
        experiment_log,
        settings["columns"]["experiment_log"],
        project_path(paths["experiment_log"]),
    )
    return {"experiment_log": len(experiment_log)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate testing fixture data.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    counts = generate_testing_assets(args.config)
    config = load_config(args.config)
    path = project_path(config["testing_generation"]["paths"]["experiment_log"])
    print(f"Wrote {counts['experiment_log']:,} rows to {path}")


if __name__ == "__main__":
    main()
