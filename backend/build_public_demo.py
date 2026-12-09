"""Rebuild the public synthetic replay and chronological benchmark."""
import csv
import json
from pathlib import Path

import pandas as pd

from tracker.domain.model import StrengthModel, backtest, forecast_with_uncertainty, simulate_lifter


def demo_workouts():
    workouts, _ = simulate_lifter(sessions=24, seed=42)
    offset = pd.Timestamp('2026-12-09', tz='UTC') - pd.Timestamp(workouts[-1].when)
    for workout in workouts:
        shifted = pd.Timestamp(workout.when) + offset
        workout.when = shifted.isoformat()
        workout.local_date = shifted.date().isoformat()
        for s in workout.sets:
            s.weight = max(5, round(s.weight / 5) * 5)
    return workouts


def snapshot(history):
    when = history[-1].when
    target = pd.Timestamp(when) + pd.Timedelta(days=3)
    model = StrengthModel().run(history)
    columns = ["when", "observed", "fresh", "smoothed_fresh", "fatigue_post", "dose"]
    return {"date": target.date().isoformat(),
            "predictions": [forecast_with_uncertainty(history, {}, target, reps, 2, 3) for reps in (5, 8)],
            "current": model.predict_at(when), "gain": model.gain_estimate(),
            "chart": model.results_frame()[columns].to_dict("records")}


def main():
    root = Path(__file__).resolve().parents[1]
    workouts = demo_workouts()
    sessions = [{"date": w.when[:10], "sets": [
        {"weight": s.weight, "reps": s.reps, "rir": s.rir} for s in w.sets]} for w in workouts]
    snapshots = [snapshot(workouts[:-1]), snapshot(workouts)]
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
