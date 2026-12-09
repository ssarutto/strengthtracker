"""Rebuild the public synthetic replay and chronological benchmark."""
import csv
import json
from pathlib import Path

import pandas as pd

from tracker.domain.model import StrengthModel, backtest, forecast_with_uncertainty, simulate_lifter


def main():
    root = Path(__file__).resolve().parents[1]
    workouts, _ = simulate_lifter(sessions=24, seed=42)
    offset = pd.Timestamp('2026-12-09', tz='UTC') - pd.Timestamp(workouts[-1].when)
    sessions = []
    snapshots = []
    for index, workout in enumerate(workouts):
        shifted = pd.Timestamp(workout.when) + offset
        workout.when = shifted.isoformat()
        workout.local_date = shifted.date().isoformat()
        for s in workout.sets:
            s.weight = max(5, round(s.weight / 5) * 5)
        sets = [{"weight": s.weight, "reps": s.reps, "rir": s.rir} for s in workout.sets]
        sessions.append({"date": workout.when[:10], "sets": sets})
        if index >= 22:
            target = pd.Timestamp(workout.when) + pd.Timedelta(days=3)
            predictions = [forecast_with_uncertainty(workouts[:index+1], {}, target, reps, 2, 3)
                           for reps in (5, 8)]
            model = StrengthModel().run(workouts[:index+1])
            columns = ["when", "observed", "fresh", "smoothed_fresh", "fatigue_post", "dose"]
            chart = model.results_frame()[columns].to_dict("records")
            snapshots.append({"date": target.date().isoformat(), "predictions": predictions,
                              "current": model.predict_at(workout.when), "gain": model.gain_estimate(),
                              "chart": chart})
    fixture = {"sessions": sessions, "snapshots": snapshots}
    (root / "mobile/src/demo.json").write_text(json.dumps(fixture, indent=2), encoding="utf-8")
    with (root / "docs/demo-sessions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Date", "Lift", "Weight (lb)", "Reps", "RIR"])
        for session in sessions:
            for s in session["sets"]:
                writer.writerow([session["date"], "Synthetic bench press", s["weight"], s["reps"], s["rir"]])
    _, metrics, _ = backtest(workouts, holdout=8)
    print(metrics.to_string(index=False))


if __name__ == "__main__":
    main()
