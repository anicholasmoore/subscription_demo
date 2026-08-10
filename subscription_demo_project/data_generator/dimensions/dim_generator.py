"""Generate dimension reference assets for the subscription demo."""

from __future__ import annotations

import argparse
import csv
import random
import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from data_generator.dimensions.dim_validation import (
    validate_dim_dates,
    validate_dimensions,
)


PROJECT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = Path(__file__).with_name("dim_generation.yml")


def load_config(config_path: Path) -> dict[str, Any]:
    """Load dimension-generation settings from YAML."""
    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict) or "dim_generation" not in config:
        raise ValueError("dim_generation.yml must contain dim_generation.")
    return config


def project_path(value: str) -> Path:
    """Resolve a config path relative to the project directory."""
    path = Path(str(value))
    if path.is_absolute():
        return path
    return PROJECT_DIR / path


def build_dim_dates(settings: dict[str, Any]) -> list[dict[str, str]]:
    """Build one deterministic row for every configured calendar date."""
    dates_config = settings["dates"]
    start_date = parse_iso_date(dates_config["start_date"])
    end_date = parse_iso_date(dates_config["end_date"])
    if start_date > end_date:
        raise ValueError("dates.start_date must be on or before dates.end_date.")

    return [
        {"date_day": format_date_iso(start_date + timedelta(days=offset))}
        for offset in range((end_date - start_date).days + 1)
    ]


def build_dim_campaign(settings: dict[str, Any]) -> list[dict[str, str]]:
    """Build campaign definitions with deterministic randomness."""
    campaign_config = settings["campaign"]
    rng = random.Random(int(settings["seed"]) + 101)
    namespace_uuid = uuid.UUID(settings["uuid_namespace"])

    campaign_types = [
        campaign_type
        for campaign_type, type_count in campaign_config["type_counts"].items()
        for _ in range(int(type_count))
    ]
    rng.shuffle(campaign_types)

    valid_start_min = parse_iso_date(campaign_config["valid_start_min"])
    valid_start_max = parse_iso_date(campaign_config["valid_start_max"])
    rows = []
    for index, campaign_type in enumerate(campaign_types, start=1):
        duration_type, duration_config = weighted_choice(
            campaign_config["duration_types"], rng
        )
        duration_days = rng.randint(
            int(duration_config["min_days"]),
            int(duration_config["max_days"]),
        )
        valid_start_dt = random_date(valid_start_min, valid_start_max, rng)
        valid_end_dt = valid_start_dt + timedelta(days=duration_days - 1)

        benefit_config = campaign_config["benefit_duration_cycles"][campaign_type]
        benefit_duration_cycles = rng.randint(
            int(benefit_config["min"]),
            int(benefit_config["max"]),
        )
        discount_amt = random_decimal_increment(
            campaign_config["discount_amt"][campaign_type], rng
        )

        term = rng.choice(campaign_config["terms"])
        type_token = campaign_config["type_tokens"][campaign_type]
        timeframe = timeframe_token(valid_start_dt, duration_type)
        campaign_cd = f"{term}_{type_token}_{timeframe}_{index:03d}"
        campaign_nm = build_campaign_name(term, campaign_type, campaign_config, rng)

        rows.append(
            {
                "campaign_uuid": deterministic_uuid(
                    namespace_uuid, "dim_campaign", campaign_cd
                ),
                "campaign_cd": campaign_cd,
                "campaign_nm": campaign_nm,
                "type": campaign_type,
                "benefit_duration_cycles": str(benefit_duration_cycles),
                "discount_amt": format_decimal(discount_amt),
                "valid_start_dt": format_date_iso(valid_start_dt),
                "valid_end_dt": format_date_iso(valid_end_dt),
            }
        )
    return rows


def build_campaign_name(
    term: str,
    campaign_type: str,
    campaign_config: dict[str, Any],
    rng: random.Random,
) -> str:
    """Build a human-facing campaign name from generated code parts."""
    display_term = term.replace("_", " ")
    suffix = rng.choice(campaign_config["name_suffixes"][campaign_type])
    return f"{display_term} {suffix}!"


def build_dim_product(settings: dict[str, Any]) -> list[dict[str, str]]:
    """Build product dimension rows from configured catalog entries."""
    namespace_uuid = uuid.UUID(settings["uuid_namespace"])
    rows = []
    for product in settings["product"]["catalog"]:
        product_nm = str(product["product_nm"])
        rows.append(
            {
                "product_uuid": deterministic_uuid(
                    namespace_uuid, "dim_product", product_nm
                ),
                "product_nm": product_nm,
                "product_category": str(product["product_category"]),
                "is_subscription_discount_eligible": str(
                    product["is_subscription_discount_eligible"]
                ),
                "usd_price": str(product["usd_price"]),
                "gem_cost": str(product["gem_cost"]),
            }
        )
    return rows


def build_dim_subscription(settings: dict[str, Any]) -> list[dict[str, str]]:
    """Build subscription tier availability rows from config."""
    rows = []
    for program in settings["subscription"]["programs"]:
        rows.append(
            {
                "subscription_version_id": str(program["subscription_version_id"]),
                "subscription_id": str(program["subscription_id"]),
                "program_tp": str(program["program_tp"]),
                "availability_phase": str(program["availability_phase"]),
                "amt": str(program["amt"]),
                "purchase_discount": str(program["purchase_discount"]),
                "start_dt": format_date_iso(parse_iso_date(program["start_dt"])),
                "end_dt": format_date_iso(parse_iso_date(program["end_dt"])),
            }
        )
    return rows


def write_csv(rows: list[dict[str, str]], columns: list[str], output_path: Path) -> None:
    """Write rows to a CSV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def load_dim_dates_to_duckdb(rows: list[dict[str, str]], database_path: Path) -> None:
    """Replace dim_dates_raw in DuckDB with the validated generated date spine."""
    import duckdb

    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(database_path))
    try:
        connection.execute("begin transaction")
        connection.execute("create or replace table dim_dates_raw (date_day date)")
        connection.executemany(
            "insert into dim_dates_raw values (?)",
            [(row["date_day"],) for row in rows],
        )
        connection.execute("commit")
    except Exception:
        connection.execute("rollback")
        raise
    finally:
        connection.close()


def random_date(start_dt: date, end_dt: date, rng: random.Random) -> date:
    """Return a random date from an inclusive date range."""
    if start_dt > end_dt:
        raise ValueError(f"start_dt {start_dt} must be on or before end_dt {end_dt}.")
    return start_dt + timedelta(days=rng.randint(0, (end_dt - start_dt).days))


def weighted_choice(
    weighted_configs: dict[str, dict[str, Any]],
    rng: random.Random,
) -> tuple[str, dict[str, Any]]:
    """Choose one config entry using its weight value."""
    labels = list(weighted_configs)
    weights = [float(weighted_configs[label]["weight"]) for label in labels]
    label = rng.choices(labels, weights=weights, k=1)[0]
    return label, weighted_configs[label]


def random_decimal_increment(
    amount_config: dict[str, Any], rng: random.Random
) -> Decimal:
    """Choose a Decimal amount from a configured inclusive range and increment."""
    min_amount = Decimal(str(amount_config["min"]))
    max_amount = Decimal(str(amount_config["max"]))
    increment = Decimal(str(amount_config["increment"]))
    increment_count = int((max_amount - min_amount) / increment)
    return min_amount + (increment * rng.randint(0, increment_count))


def timeframe_token(valid_start_dt: date, duration_type: str) -> str:
    """Build the timeframe piece of a campaign code."""
    if duration_type == "year_long":
        return f"Y{valid_start_dt.year}"
    if duration_type == "seasonal":
        quarter = ((valid_start_dt.month - 1) // 3) + 1
        return f"S{valid_start_dt.year}Q{quarter}"
    return f"M{valid_start_dt.year}{valid_start_dt.month:02d}"


def deterministic_uuid(namespace_uuid: uuid.UUID, *parts: str) -> str:
    """Build a stable UUID from business-key parts."""
    return str(uuid.uuid5(namespace_uuid, ":".join(str(part) for part in parts)))


def parse_iso_date(value: str) -> date:
    """Parse ISO config dates."""
    return date.fromisoformat(str(value))


def format_date_iso(value: date) -> str:
    """Format reference-asset dates as ISO YYYY-MM-DD values."""
    return value.isoformat()


def format_decimal(value: Decimal) -> str:
    """Format currency-like Decimal values with two decimal places."""
    return f"{value:.2f}"


def generate_dimensions(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, int]:
    """Generate and write all dimension reference assets."""
    config = load_config(config_path)
    settings = config["dim_generation"]
    paths = settings["paths"]

    dim_dates = build_dim_dates(settings)
    dim_campaign = build_dim_campaign(settings)
    dim_product = build_dim_product(settings)
    dim_subscription = build_dim_subscription(settings)

    validate_dimensions(
        dim_dates=dim_dates,
        dim_campaign=dim_campaign,
        dim_product=dim_product,
        dim_subscription=dim_subscription,
        config=config,
    )

    write_csv(
        dim_dates,
        settings["columns"]["dim_dates"],
        project_path(paths["dim_dates"]),
    )
    write_csv(
        dim_campaign,
        settings["columns"]["dim_campaign"],
        project_path(paths["dim_campaign"]),
    )
    write_csv(
        dim_product,
        settings["columns"]["dim_product"],
        project_path(paths["dim_product"]),
    )
    write_csv(
        dim_subscription,
        settings["columns"]["dim_subscription"],
        project_path(paths["dim_subscription"]),
    )

    return {
        "dim_dates": len(dim_dates),
        "dim_campaign": len(dim_campaign),
        "dim_product": len(dim_product),
        "dim_subscription": len(dim_subscription),
    }


def generate_dates(config_path: Path = DEFAULT_CONFIG_PATH) -> list[dict[str, str]]:
    """Generate, validate, and write only the calendar-date source asset."""
    config = load_config(config_path)
    settings = config["dim_generation"]
    rows = build_dim_dates(settings)
    validate_dim_dates(rows, settings)
    write_csv(
        rows,
        settings["columns"]["dim_dates"],
        project_path(settings["paths"]["dim_dates"]),
    )
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate dimension reference data.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument(
        "--dates-only",
        action="store_true",
        help="Generate only dim_dates.csv without rewriting the other dimensions.",
    )
    parser.add_argument(
        "--load-dates-duckdb",
        type=Path,
        help="Also replace dim_dates_raw in the supplied DuckDB database.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    settings = config["dim_generation"]
    paths = settings["paths"]

    if args.dates_only:
        dim_dates = generate_dates(args.config)
        print(f"Wrote {len(dim_dates):,} rows to {project_path(paths['dim_dates'])}")
        if args.load_dates_duckdb:
            database_path = project_path(str(args.load_dates_duckdb))
            load_dim_dates_to_duckdb(dim_dates, database_path)
            print(f"Loaded {len(dim_dates):,} rows into {database_path}:dim_dates_raw")
        return

    counts = generate_dimensions(args.config)
    print(f"Wrote {counts['dim_dates']:,} rows to {project_path(paths['dim_dates'])}")
    print(f"Wrote {counts['dim_campaign']:,} rows to {project_path(paths['dim_campaign'])}")
    print(f"Wrote {counts['dim_product']:,} rows to {project_path(paths['dim_product'])}")
    print(
        f"Wrote {counts['dim_subscription']:,} rows to "
        f"{project_path(paths['dim_subscription'])}"
    )
    if args.load_dates_duckdb:
        dim_dates = build_dim_dates(settings)
        database_path = project_path(str(args.load_dates_duckdb))
        load_dim_dates_to_duckdb(dim_dates, database_path)
        print(f"Loaded {len(dim_dates):,} rows into {database_path}:dim_dates_raw")


if __name__ == "__main__":
    main()
