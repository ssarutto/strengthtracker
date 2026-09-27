"""Pure domain logic ported from StrengthTracker 3; no web-framework imports."""
from __future__ import annotations
import hashlib, io, json, logging, math, re, unicodedata, zipfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from scipy.optimize import brentq, minimize
from scipy.special import logsumexp, ndtr
from .model import *

def raw_frame(workouts, unit="lb"):
    factor = LB_PER_KG if unit == "kg" else 1.0
    columns = ["date", "performed_at", "lift", "session_tag", "set_number", "weight", "unit", "reps", "rir", "set_type", "include_in_estimate", "notes"]
    return pd.DataFrame([{"date": w.local_date, "performed_at": w.when, "lift": w.lift, "session_tag": w.session_tag,
                          "set_number": s.set_number, "weight": round(s.weight / factor, 6), "unit": unit,
                          "reps": s.reps, "rir": s.rir, "set_type": s.set_type, "include_in_estimate": s.include_in_estimate, "notes": w.notes}
                         for w in workouts for s in w.sets], columns=columns)

def excel_export(db, user_id, lift_id=None):
    """App-side Excel export retains the original app's pandas/openpyxl dependency."""
    output = io.BytesIO()
    profile = db.profile(user_id)
    workouts = db.get_workouts(user_id, lift_id)
    frames, parameters, grids = [], [], []
    for lift in db.get_lifts(user_id):
        if lift_id is not None and lift["id"] != lift_id:
            continue
        config = db.load_config(user_id, lift["id"])
        model = StrengthModel(config["params"]).run([w for w in workouts if w.lift_id == lift["id"]])
        frame = model.results_frame()
        if not frame.empty:
            frames.append(frame.assign(lift=lift["name"], model_version=MODEL_VERSION, internal_unit="lb"))
        parameters.extend({"lift": lift["name"], "parameter": k, "value": v, "model_version": MODEL_VERSION} for k, v in config["params"].items())
        grids.extend(dict(lift=lift["name"], **row) for row in config.get("calibration", {}).get("grid", []))
    forecasts = [{"id": r["id"], "lift_id": r["lift_id"], "issued_at": r["issued_at"], "target_at": r["target_at"],
                  "mean_lb": r["snapshot"]["prediction"]["mean"], "low_lb": r["snapshot"]["prediction"]["low"],
                  "high_lb": r["snapshot"]["prediction"]["high"], "training_hash": r["snapshot"]["training_hash"]}
                 for r in db.forecasts(user_id, lift_id)]
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        # Always create a visible sheet, including for empty lifts/accounts.
        raw_frame(workouts, profile["display_unit"]).to_excel(writer, sheet_name="workout sets", index=False)
        (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["when", "lift", "fresh"])).to_excel(writer, sheet_name="model results", index=False)
        pd.DataFrame(parameters, columns=["lift", "parameter", "value", "model_version"]).to_excel(writer, sheet_name="parameters", index=False)
        pd.DataFrame(grids, columns=["lift", "half_life_days", "b_fraction", "weight"]).to_excel(writer, sheet_name="parameter grid", index=False)
        pd.DataFrame(forecasts).to_excel(writer, sheet_name="stored forecasts", index=False)
        for sheet in writer.book.worksheets:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for row in sheet:
                for cell in row:
                    # Treat user-entered notes/names as text, never spreadsheet formulas.
                    if isinstance(cell.value, str):
                        cell.data_type = "s"
    return output.getvalue()

def backup_json(db, user_id):
    return json.dumps({"app_version": APP_VERSION, "model_version": MODEL_VERSION, "internal_unit": "lb",
                       "exported_at": utcnow().isoformat(), "profile": db.profile(user_id),
                       "workouts": [asdict(w) for w in db.get_workouts(user_id)],
                       "configs": [{"lift": l["name"], "config": db.load_config(user_id, l["id"])} for l in db.get_lifts(user_id)],
                       "forecasts": db.forecasts(user_id)}, indent=2, allow_nan=False).encode()

def score_stored_forecasts(db, user_id, lift_id):
    history = ordered_sessions(db.get_workouts(user_id, lift_id))
    rows = []
    for record in db.forecasts(user_id, lift_id):
        snap = record["snapshot"]
        issued, target = stamp(record["issued_at"]), stamp(record["target_at"])
        zone = snap.get("timezone", "UTC")
        training = [w for w in history if stamp(w.when) <= stamp(snap["training_through"])]
        status = "awaiting matching session"
        actual = error = covered = score = None
        candidates = [w for w in history if str(stamp(w.when).tz_convert(zone).date()) == str(target.tz_convert(zone).date()) and w.session_tag == snap.get("session_tag", "daily")]
        if data_hash(training) != snap["training_hash"]:
            status = "history revised; excluded from prospective scoring"
        elif len(candidates) > 1:
            status = "multiple matching sessions; use distinct session labels"
        elif candidates:
            w = candidates[0]
            if stamp(w.when) <= issued:
                status = "session time does not establish a prospective forecast"
            else:
                obs = session_observation(w.sets, snap["prediction"]["reference"], snap["config"]["params"])
                if obs:
                    actual = obs["mean"]
                    pred = snap["prediction"]
                    error, covered = actual - pred["mean"], pred["low"] <= actual <= pred["high"]
                    components = pred.get("mixture", [{"mean": pred["mean"], "variance": pred["variance"], "weight": 1.0}])
                    score = float(logsumexp([math.log(max(c["weight"], 1e-300)) - 0.5 * (math.log(2 * math.pi * c["variance"]) + (actual - c["mean"])**2 / c["variance"]) for c in components]))
                    same = obs["n"] == pred["count"] and all(s.reps == pred["reps"] and s.rir == pred["rir"] for s in w.sets if s.estimated_1rm() is not None)
                    status = "scored" if same else "scheme changed; descriptive comparison only"
                    if abs((stamp(w.when) - target).total_seconds()) > 60:
                        status = "session timing changed; descriptive comparison only"
                    if any(stamp(snap["training_through"]) < stamp(other.when) < stamp(w.when) for other in history):
                        status = "intervening training; descriptive comparison only"
                else:
                    status = "matching session has no eligible set"
        rows.append({"issued": record["issued_at"], "target": record["target_at"], "prediction_lb": snap["prediction"]["mean"],
                     "observed_lb": actual, "error_lb": error, "covered_95": covered, "log_score": score, "status": status})
    return pd.DataFrame(rows)

