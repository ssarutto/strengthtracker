# Forecast evaluation

The public replay uses 24 synthetic sessions from one simulated lifter. From the repository root, activate the backend environment, change to `backend/`, and run `python build_public_demo.py`. Seed 42 fixes the simulation. Loads are rounded to the nearest five pounds. The command rebuilds the [sample sets](demo-sessions.csv), both demo snapshots, and the benchmark printed below.

## Eight successive predictions

The first 16 sessions supply the initial history. Each prediction uses only sessions preceding its target. Error measures the difference between predicted and observed session performance in pounds. Coverage counts observations inside the nominal 95% prediction interval.

| Predictor | Mean absolute error | Root mean square error | Coverage |
| --- | ---: | ---: | ---: |
| Last session | 16.15 lb | 18.58 lb | 5/8 |
| Exponentially weighted mean, weight 0.3 | 15.04 lb | 17.76 lb | 7/8 |
| Two-state model | 10.51 lb | 12.16 lb | 8/8 |

The simulator shares assumptions with the estimator. Eight predictions illustrate how the pipeline works and give little evidence about coverage on real athletes.

## Historical comparison

A separate research run evaluated 64 held-out forecasts across two lifters. The exponentially weighted average led on session-weighted normalized absolute error (5.83%), followed by the five-session mean (6.07%), the one-state candidate (6.14%), the two-state candidate without dose (6.21%), and the dose-driven candidate (6.24%). Sparse effort records limit what observed performances reveal about capacity. A later owner-confirmed correction to one source weight was recorded after the evaluation. The published comparison uses the frozen data. Private histories are excluded from the public replay.

## Development priorities

1. Collect prospective forecast/outcome pairs with observed effort and adherence. Keep missing effort explicit and retain failed attempts.
2. Compare candidates and simple baselines on identical forecast dates using only information available at issuance. Report error and interval coverage by lifter as well as in aggregate.
3. Reconsider the production estimator when results replicate across a broader sample. Evaluating recommended training policies requires outcomes under those policies.
