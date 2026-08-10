"""Run the clean data-generation pipeline in dependency order."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
PIPELINE_STEPS = [
    ("dimensions", "data_generator.dimensions.dim_generator"),
    ("customers", "data_generator.shared.customer_gen"),
    ("testing", "data_generator.testing.testing_generator"),
    ("subscribers", "data_generator.shared.subscriber_gen"),
    ("transactions", "data_generator.transactions.transaction_gen"),
]


def selected_steps(
    start_at: str,
    stop_after: str,
    skip_transactions: bool,
) -> list[tuple[str, str]]:
    """Return the requested contiguous slice of pipeline steps."""
    step_names = [name for name, _module in PIPELINE_STEPS]
    start_index = step_names.index(start_at)
    stop_index = step_names.index(stop_after)
    if start_index > stop_index:
        raise ValueError("--start-at must come before or equal --stop-after.")

    steps = PIPELINE_STEPS[start_index : stop_index + 1]
    if skip_transactions:
        steps = [step for step in steps if step[0] != "transactions"]
    return steps


def run_pipeline(args: argparse.Namespace) -> None:
    """Run selected generator modules as subprocesses."""
    for step_name, module_name in selected_steps(
        args.start_at,
        args.stop_after,
        args.skip_transactions,
    ):
        command = [args.python, "-m", module_name]
        print(f"[{step_name}] {' '.join(command)}", flush=True)
        subprocess.run(command, cwd=PROJECT_DIR, check=True)


def parse_args() -> argparse.Namespace:
    step_names = [name for name, _module in PIPELINE_STEPS]
    parser = argparse.ArgumentParser(description="Run the clean data pipeline.")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--start-at", choices=step_names, default=step_names[0])
    parser.add_argument("--stop-after", choices=step_names, default=step_names[-1])
    parser.add_argument(
        "--skip-transactions",
        action="store_true",
        help="Run through subscribers but skip the large transaction table.",
    )
    return parser.parse_args()


def main() -> None:
    run_pipeline(parse_args())


if __name__ == "__main__":
    main()
