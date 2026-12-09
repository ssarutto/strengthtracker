# StrengthTracker · From workout history to the next working weight

Choosing a working weight gets harder when recent sessions reflect both strength and fatigue. StrengthTracker uses logged sets and reported reps in reserve (RIR) to estimate capacity, quantify forecast uncertainty, and suggest weight, sets, and reps for the next session.

[Open the public demo](https://hermes-kifs.onrender.com/?demo=1) or choose **Demo Mode** on the sign-in screen.

![Demo Home showing available and fresh bench press capacity, the predictive range, and performance over time](docs/demo-overview.png)

## Walk through a training session

1. Open **Home** to see the sample lifter's next prescription. Switch between three sets of five and three sets of eight to see how the working weight changes.
2. Open **Log** and choose **Log sample session**. The replay advances by one workout and displays the forecast generated from the updated history.
3. Open **Past** to inspect the recorded sets. **Reset demo** returns to the original history. Choose Edit weights on any session and save to see the Python estimator replay the revised history. Edits last until you reset or exit.

## How the forecast works

A two-state filter tracks fresh strength and a fatigue offset. Sets in the same session share some error, so logging three sets cannot eliminate uncertainty about the day. The backend supports parameter calibration, propagates uncertainty into forecasts, and evaluates predictions chronologically. [Mathematics and assumptions](docs/model.md)

## Results and limitations

In a separate historical benchmark on 64 held-out sessions from two lifters, normalized absolute error averaged 8.21% for last session, 6.07% for a five-session mean, 5.83% for an exponentially weighted average, and 6.24% for a dose-driven research model. The target was demonstrated performance under historical training choices. The logs lacked effort labels. We retained the production estimator pending prospective comparisons with observed effort and adherence. Prescription-completion probabilities remain a research objective.

## Reproduce the synthetic example

With the backend environment below activated, run `python build_public_demo.py` from `backend/`. It generates a 24-session seeded history, the two replay snapshots, and an eight-session chronological backtest against last-session and exponentially weighted baselines. [Sample workout CSV](docs/demo-sessions.csv) · [Evaluation design](docs/evaluation.md)

## Run locally

From the repository root, create and activate a Python 3.12 environment. Install the backend and start the API:

```sh
cd backend
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

In another terminal with the same environment active, run `python manage.py runworker` from `backend/`. From `mobile/`, run `npm ci`, copy `.env.example` to `.env`, then run `npm start` and press **w** for web.

Run `python manage.py test tracker.tests --noinput` from `backend/`. From `mobile/`, run `npm test` and `npm run typecheck`.

## Project documentation

[Architecture](docs/architecture.md) | [API](docs/api.md) | [Model](docs/model.md) | [Evaluation](docs/evaluation.md) | [Device setup, imports and deployment](docs/operations.md) | [Legacy migration](docs/migration.md) | [Validation record](docs/validation.md)
