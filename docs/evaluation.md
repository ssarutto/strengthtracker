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

The historical endpoint was the best demonstrated set in a session. For completed sets with 1-10 reps, compute D = max(36 * load in pounds / (37 - reps)). Effort was unrecorded and failed reps were omitted. An easy training day can therefore produce a low D even when fresh strength is stable.

Within each lifter and exercise series, the scale S was the median D of the first 20 eligible sessions. For a group of N forecasts, normalized MAE (%) = (100/N) * sum(abs(predicted D - observed D) / S), using each forecast's own series scale. The pooled column weights sessions equally. Equal-series scoring averages the four series means.

Each series reserved its last fifth of eligible sessions, rounded up. Chronological development/reserved counts were 138/35 for L2 squat, 26/7 for L2 deadlift, 44/11 for L2 bench and 44/11 for L3 squat. After a 20-session warm start there were 172 development predictions. All seven methods then scored the same 64 terminal sessions once with the next workout date given. Each prediction preceded its observation. Subsequent predictions could use newly observed outcomes. Parameters and split membership were frozen before opening the holdout, with no holdout tuning.

| Method | L2 (53) | L3 (11) | Pooled (64) |
|---|---:|---:|---:|
| Previous session | 8.12 | 8.64 | 8.21 |
| Expanding mean | 6.89 | 6.87 | 6.89 |
| Latest five mean | 6.32 | 4.91 | 6.07 |
| EWMA (weight 0.2) | 5.91 | 5.47 | 5.83 |
| One-state filter | 6.21 | 5.76 | 6.14 |
| Two-state, no dose | 6.27 | 5.96 | 6.21 |
| Two-state, volume dose | 6.25 | 6.21 | 6.24 |

The one-state research filter tracks a random-walk level in log(D/S). The two-state filters add a mean-reverting decrement, with or without a training-volume input. All three predict the median demonstrated session maximum. Coefficients were fixed before scoring. In log units the level innovation SD was 0.012 per square root day and the observation SD was 0.08. The transient term decayed by exp(-days/4) with stationary SD 0.05. Only the dose variant added 0.025 times previous-session volume divided by the median volume of the first 20 sessions before decay. Volume was the sum of load times completed reps across sets. The deployed session-Gaussian estimator instead updates fresh strength and fatigue in pounds from effort-labeled sets and predicts performance for a requested scheme. Its prescription accuracy was outside this historical test. Frozen estimator revision `bccdce3`, scoring driver `953cfa0`.

**Source correction.** A development-set load recorded as 2,956 lb was later confirmed as 295 lb. The predeclared omission sensitivity removed that set and retained the original holdout. Pooled expanding-mean error rose from 6.89% to 8.99%. All other pooled scores were unchanged to two decimal places. Substituting 295 lb preserves a set and its contribution to workload. The corrected normalization has no published holdout score. The frozen figures above use the original recorded load.

## Development priorities

1. Collect prospective forecast/outcome pairs with observed effort and adherence. Keep missing effort explicit and retain failed attempts.
2. Compare candidates and simple baselines on identical forecast dates using only information available at issuance. Report error and interval coverage by lifter as well as in aggregate.
3. Reconsider the production estimator when results replicate across a broader sample. Evaluating recommended training policies requires outcomes under those policies.
