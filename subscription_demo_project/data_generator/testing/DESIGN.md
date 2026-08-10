# Testing Generator Design

`testing` owns generated assets that support tests, experiments, or future
controlled dirty-data injection. It does not own core business dimensions.

## Experiment Log

`testing_generator.py` reads `data/customers.csv` and writes
`data/experiment_log.csv` from `testing_generation.yml`.

The current experiment is `Dungeon_master_Test`.

Key rules:

- 8,500 customers are assigned to the experiment.
- 850 treatment customers receive `subscribed_dt`.
- Only customers whose active window overlaps the test window are eligible.
- Treatment customers are drawn from `Ever Subscribed` customers.
- Control rows use the configured not-allowed arm.
- Nullable dates are written as literal `NULL`.

`chaos_injector.py` is kept here as the placeholder for future noisy-data
fixtures layered after the clean baseline.
