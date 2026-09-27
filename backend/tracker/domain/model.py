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
APP_VERSION = "4.0.0"

MODEL_VERSION = "session-gaussian-3"

LB_PER_KG = 2.2046226218487757

MAX_IMPORT_ROWS = 100_000

MAX_IMPORT_SETS = 250_000

LOG = logging.getLogger("strengthtracker")

H = np.array([1.0, -1.0])

I2 = np.eye(2)

def utcnow() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")

def stamp(value: Any, tz: str = "UTC", dayfirst: bool = False) -> pd.Timestamp:
    """Canonical UTC timestamp. Naive values are interpreted in the chosen zone."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        raise ValueError("date is missing")
    if isinstance(value, (float, int, np.integer, np.floating)):
        if not 1 <= float(value) <= 100_000:
            raise ValueError("unrecognized numeric date")
        value = pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(value))
    if isinstance(value, str):
        value = value.strip()
        if re.fullmatch(r"\d{4}-\d\d-\d\d(?:[T ].*)?", value):
            result = pd.Timestamp(value)
        else:
            result = pd.Timestamp(pd.to_datetime(value, dayfirst=dayfirst, errors="raise"))
    else:
        result = pd.Timestamp(value)
    if pd.isna(result):
        raise ValueError("date is missing")
    if result.tzinfo is None:
        try:
            result = result.tz_localize(tz, ambiguous="raise", nonexistent="raise")
        except Exception as exc:
            raise ValueError("date/time or timezone is ambiguous or invalid; use an explicit UTC offset for daylight-saving transitions") from exc
    return result.tz_convert("UTC")

def clean_name(value: Any) -> str:
    name = " ".join(str(value).strip().split())
    if not name or name.lower() in {"nan", "none"} or len(name) > 160:
        raise ValueError("provide a lift name of 1–160 characters")
    return name

def finite_number(value: Any, label: str, low: float, high: float, integer=False) -> float:
    try:
        n = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be a number") from None
    if not math.isfinite(n) or not low <= n <= high or (integer and n != int(n)):
        suffix = "whole number " if integer else "number "
        raise ValueError(f"{label} must be a {suffix}between {low:g} and {high:g}")
    return int(n) if integer else n

def truth(value: Any, default: bool = True) -> bool:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return default
    if isinstance(value, str):
        if value.strip().lower() in {"true", "yes", "y", "1", "include"}:
            return True
        if value.strip().lower() in {"false", "no", "n", "0", "exclude"}:
            return False
        raise ValueError("include must be yes/no or true/false")
    if value in (True, False, 0, 1):
        return bool(value)
    raise ValueError("include must be yes/no or true/false")

@dataclass
class WorkoutSet:
    weight: float
    reps: int
    rir: Optional[float] = 2.0
    set_number: int = 1
    set_type: str = "work"
    include_in_estimate: bool = True

    def validate(self):
        self.weight = finite_number(self.weight, "weight (lb)", 0, 10000)
        self.reps = finite_number(self.reps, "reps", 1, 100, True)
        self.set_number = finite_number(self.set_number, "set number", 1, MAX_IMPORT_SETS, True)
        if self.rir is not None and not pd.isna(self.rir):
            self.rir = finite_number(self.rir, "rir", 0, 10)
        else:
            self.rir = None
        self.set_type = str(self.set_type).lower().strip()
        if self.set_type not in {"work", "warmup"}:
            raise ValueError("set type must be work or warmup")
        self.include_in_estimate = truth(self.include_in_estimate)
        return self

    def exclusion_reason(self) -> str:
        if not self.include_in_estimate:
            return "excluded by you"
        if self.set_type == "warmup":
            return "warmup"
        if self.weight <= 0:
            return "zero external load"
        if self.rir is None:
            return "rir missing"
        if self.rir > 4:
            return "rir above 4"
        if self.reps + self.rir > 10:
            return "effective reps above 10"
        return ""

    def estimated_1rm(self) -> Optional[float]:
        if self.exclusion_reason():
            return None
        return 36.0 * self.weight / (37.0 - self.reps - self.rir)

    def variance(self, reference: float, params: dict) -> float:
        """Delta approximation at a fixed reference, never at the current residual."""
        effective = self.reps + (self.rir or 0.0)
        derivative = reference / (37.0 - effective)
        rir_sd = params["rir_sd_reps"] * (1.0 + 0.15 * (self.rir or 0.0))
        rep_multiplier = 1.0 + 0.04 * max(0.0, effective - 5.0)
        return (params["set_sd_fraction"] * reference * rep_multiplier) ** 2 + (derivative * rir_sd) ** 2

    def dose(self, reference: float, params: dict) -> float:
        q = self.rir if self.rir is not None else 3.0
        mult = 1.0 + params["rir_penalty"] * max(0.0, 3.0 - q)
        warmup = params["warmup_fraction"] if self.set_type == "warmup" else 1.0
        return self.reps * (self.weight / reference) ** params["intensity_power"] * mult * warmup

@dataclass
class Workout:
    when: str
    lift: str
    sets: list[WorkoutSet]
    notes: str = ""
    session_tag: str = "daily"
    id: Optional[int] = None
    lift_id: Optional[int] = None
    version: int = 0
    source: str = "manual"
    local_date: str = ""

    def validate(self, allow_future: bool = False):
        t = stamp(self.when)
        if t.year < 1900 or (not allow_future and t > utcnow() + pd.Timedelta(minutes=5)):
            raise ValueError("completed workouts must have a valid date/time in the past")
        self.when = t.isoformat()
        self.local_date = self.local_date or str(t.date())
        self.lift = clean_name(self.lift)
        self.session_tag = str(self.session_tag).strip()[:160] or "daily"
        self.notes = str(self.notes or "")[:10000]
        if not self.sets or len(self.sets) > 1000:
            raise ValueError("each lift session needs between 1 and 1000 sets")
        for i, s in enumerate(self.sets, 1):
            s.validate()
            s.set_number = i
        return self

    def fingerprint(self) -> str:
        data = [stamp(self.when).isoformat(), self.lift.casefold(), self.session_tag,
                [[round(s.weight, 5), s.reps, s.rir, s.set_type, bool(s.include_in_estimate)] for s in self.sets]]
        return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()

def ordered_sessions(workouts: list[Workout]) -> list[Workout]:
    """Combine records from one real lift/session before applying its dose once."""
    merged: dict[tuple, Workout] = {}
    for w in sorted(workouts, key=lambda x: (stamp(x.when), x.id or 0)):
        key = (stamp(w.when).isoformat(), w.lift.casefold(), w.session_tag)
        if key not in merged:
            merged[key] = Workout(w.when, w.lift, [], w.notes, w.session_tag, w.id, w.lift_id, w.version, w.source, w.local_date)
        merged[key].sets.extend(WorkoutSet(**asdict(s)) for s in w.sets)
    result = list(merged.values())
    for w in result:
        for i, s in enumerate(w.sets, 1):
            s.set_number = i
    return result

def data_hash(workouts: list[Workout]) -> str:
    return hashlib.sha256("|".join(w.fingerprint() for w in ordered_sessions(workouts)).encode()).hexdigest()

DEFAULT_PARAMS = {
    "half_life_days": 2.4,
    "b_fraction": 0.003,
    "strength_rw_sd_fraction": 0.003,
    "fatigue_stationary_sd_fraction": 0.02,
    "session_sd_fraction": 0.025,
    "set_sd_fraction": 0.015,
    "rir_sd_reps": 0.75,
    "initial_fatigue_sd_fraction": 0.05,
    "intensity_power": 2.0,
    "rir_penalty": 0.30,
    "warmup_fraction": 0.35,
}

PARAM_BOUNDS = {
    "half_life_days": (0.25, 21.0), "b_fraction": (0.00002, 0.03),
    "strength_rw_sd_fraction": (0.0001, 0.03),
    "fatigue_stationary_sd_fraction": (0.001, 0.15),
    "session_sd_fraction": (0.003, 0.15), "set_sd_fraction": (0.002, 0.10),
    "rir_sd_reps": (0.1, 3.0), "initial_fatigue_sd_fraction": (0.005, 0.3),
    "intensity_power": (1.0, 4.0), "rir_penalty": (0.0, 1.0), "warmup_fraction": (0.0, 1.0),
}

def checked_params(values: Optional[dict] = None) -> dict:
    result = dict(DEFAULT_PARAMS)
    for key, value in (values or {}).items():
        if key in result:
            lo, hi = PARAM_BOUNDS[key]
            result[key] = finite_number(value, key, 0 if key == "b_fraction" else lo, hi)
    return result

def session_observation(sets: list[WorkoutSet], reference: float, params: dict) -> Optional[dict]:
    selected = [s for s in sets if s.estimated_1rm() is not None]
    if not selected:
        return None
    y = np.array([s.estimated_1rm() for s in selected], dtype=float)
    r = np.array([s.variance(reference, params) for s in selected])
    precision = 1.0 / r
    total = float(precision.sum())
    mean = float(np.dot(precision, y) / total)
    shared = (params["session_sd_fraction"] * reference) ** 2
    return {"mean": mean, "r_mean": shared + 1.0 / total, "shared": shared,
            "y": y, "r": r, "precision_sum": total, "n": len(y),
            "within_ss": float(np.dot(precision, (y - mean) ** 2))}

class StrengthModel:
    """Conditional linear Gaussian model with a shared session observation error.

    State is pre-dose fresh capacity and signed fatigue/readiness offset, in lb.
    Dose uses the fixed reference from the first eligible session. Initial data
    condition the model and are excluded from its likelihood. No residual-dependent
    variance inflation or automatic gain is used.
    """
    DEFAULT_PARAMS = DEFAULT_PARAMS

    def __init__(self, params: Optional[dict] = None):
        self.params = checked_params(params)
        self.reference = None
        self.state = None
        self.P = None
        self.last_date = None
        self.records: list[dict] = []
        self.sessions: list[Workout] = []
        self.log_likelihood = 0.0

    def transition(self, dt: float):
        if dt < -1e-9:
            raise ValueError("model dates must be chronological")
        dt = max(0.0, dt)
        d = 2.0 ** (-dt / self.params["half_life_days"])
        a = np.diag([1.0, d])
        q = np.diag([(self.reference * self.params["strength_rw_sd_fraction"]) ** 2 * dt,
                     (self.reference * self.params["fatigue_stationary_sd_fraction"]) ** 2 * (1 - d * d)])
        return a, q

    def evolve(self, state, covariance, dt: float):
        a, q = self.transition(dt)
        return a @ state, a @ covariance @ a.T + q

    def run(self, workouts: list[Workout]):
        self.sessions = ordered_sessions(workouts)
        self.records = []
        self.log_likelihood = 0.0
        self.state = self.P = self.last_date = self.reference = None
        first = next((i for i, w in enumerate(self.sessions) if any(s.estimated_1rm() is not None for s in w.sets)), None)
        if first is None:
            return self
        first_w = self.sessions[first]
        ys = [s.estimated_1rm() for s in first_w.sets if s.estimated_1rm() is not None]
        self.reference = max(float(np.median(ys)), 1.0)
        f0 = sum(self.params["b_fraction"] * self.reference * sum(s.dose(self.reference, self.params) for s in w.sets)
                 * 2 ** (-(stamp(first_w.when) - stamp(w.when)).total_seconds() / 86400 / self.params["half_life_days"])
                 for w in self.sessions[:first])
        for i, w in enumerate(self.sessions[first:]):
            current = stamp(w.when)
            obs = session_observation(w.sets, self.reference, self.params)
            dose = float(sum(s.dose(self.reference, self.params) for s in w.sets))
            input_f = self.params["b_fraction"] * self.reference * dose
            if i == 0:
                mad = 1.4826 * float(np.median(np.abs(np.asarray(ys) - self.reference)))
                vc = max(obs["r_mean"], mad * mad / max(1, obs["n"]))
                vf = (self.reference * self.params["initial_fatigue_sd_fraction"]) ** 2
                x = np.array([self.reference + f0, f0])
                p = np.array([[vc + vf, vf], [vf, vf]])
                predicted_x, predicted_p = x.copy(), p.copy()
                dt, logp, innovation, z, forecast, forecast_var = 0.0, None, None, None, None, None
                a = I2.copy()
            else:
                dt = (current - self.last_date).total_seconds() / 86400
                a, _ = self.transition(dt)
                predicted_x, predicted_p = self.evolve(self.state, self.P, dt)
                x, p = predicted_x.copy(), predicted_p.copy()
                forecast = float(H @ x)
                innovation = z = logp = forecast_var = None
                if obs is not None:
                    pc = max(float(H @ p @ H), 0.0)
                    forecast_var = pc + obs["r_mean"]
                    innovation = obs["mean"] - forecast
                    z = innovation / math.sqrt(forecast_var)
                    # determinant lemma and Sherman–Morrison, expressed stably:
                    logdet = float(np.log(obs["r"]).sum()) + math.log1p((pc + obs["shared"]) * obs["precision_sum"])
                    mahal = obs["within_ss"] + innovation * innovation / forecast_var
                    logp = -0.5 * (obs["n"] * math.log(2 * math.pi) + logdet + mahal)
                    self.log_likelihood += logp
                    gain = p @ H / forecast_var
                    x = x + gain * innovation
                    ikh = I2 - np.outer(gain, H)
                    p = ikh @ p @ ikh.T + np.outer(gain, gain) * obs["r_mean"]
                    p = (p + p.T) * 0.5
            record = {"when": w.when, "session_tag": w.session_tag, "workout_id": w.id,
                      "num_sets": len(w.sets), "eligible_sets": obs["n"] if obs else 0,
                      "observed": obs["mean"] if obs else None, "predicted": forecast,
                      "prediction_variance": forecast_var, "innovation": innovation,
                      "z": z, "log_density": logp, "days": dt, "dose": dose,
                      "input_f": input_f, "filtered_x": x.copy(), "filtered_p": p.copy(),
                      "predicted_x": predicted_x, "predicted_p": predicted_p, "a": a,
                      "fresh": float(x[0]), "fatigue_pre": float(x[1]),
                      "fatigue_post": float(x[1] + input_f), "available": float(H @ x)}
            self.records.append(record)
            self.state, self.P = x + np.array([0.0, input_f]), p.copy()
            self.last_date = current
        self.smooth()
        return self

    def smooth(self):
        if not self.records:
            return
        last = self.records[-1]
        xs, ps = last["filtered_x"].copy(), last["filtered_p"].copy()
        cross_to_last = ps.copy()
        last.update(smoothed_x=xs.copy(), smoothed_p=ps.copy(), smooth_cross_last=cross_to_last.copy())
        for i in range(len(self.records) - 2, -1, -1):
            r, nxt = self.records[i], self.records[i + 1]
            j = np.linalg.solve(nxt["predicted_p"], nxt["a"] @ r["filtered_p"]).T
            xs = r["filtered_x"] + j @ (xs - nxt["predicted_x"])
            ps = r["filtered_p"] + j @ (ps - nxt["predicted_p"]) @ j.T
            ps = (ps + ps.T) * 0.5
            cross_to_last = j @ cross_to_last
            r.update(smoothed_x=xs.copy(), smoothed_p=ps.copy(), smooth_cross_last=cross_to_last.copy())

    def gain_estimate(self):
        if not self.records:
            return None
        first, last = self.records[0], self.records[-1]
        gain = float(last["smoothed_x"][0] - first["smoothed_x"][0])
        var = float(last["smoothed_p"][0, 0] + first["smoothed_p"][0, 0] - 2 * first["smooth_cross_last"][0, 0])
        return gain, 1.96 * math.sqrt(max(0.0, var))

    def typical_interval_days(self):
        intervals = [r["days"] for r in self.records if r["days"] > 0]
        return float(np.median(intervals)) if intervals else 3.0

    def predict_at(self, target: Any, reps: int = 5, rir: float = 2, count: int = 1) -> dict:
        if self.state is None:
            raise ValueError("log an eligible work set before making a forecast")
        target = stamp(target)
        dt = (target - self.last_date).total_seconds() / 86400
        x, p = self.evolve(self.state, self.P, dt)
        mean = float(H @ x)
        count = finite_number(count, "sets", 1, 100, True)
        probe = WorkoutSet(1.0, int(reps), float(rir))
        if probe.exclusion_reason():
            raise ValueError("forecast reference sets require rir ≤ 4 and reps + rir ≤ 10")
        rv = (self.reference * self.params["session_sd_fraction"]) ** 2 + probe.variance(self.reference, self.params) / count
        latent_var = max(0.0, float(H @ p @ H))
        var = latent_var + rv
        return {"when": target.isoformat(), "mean": mean, "variance": var,
                "low": mean - 1.96 * math.sqrt(var), "high": mean + 1.96 * math.sqrt(var),
                "fresh": float(x[0]), "fatigue": float(x[1]), "latent_variance": latent_var,
                "reference": self.reference, "reps": reps, "rir": rir, "count": count}

    def project(self, dates: list[Any], dose: Optional[float] = None) -> pd.DataFrame:
        if self.state is None:
            return pd.DataFrame()
        x, p, previous = self.state.copy(), self.P.copy(), self.last_date
        planned = float(np.mean([r["dose"] for r in self.records[-8:]])) if dose is None else max(0.0, float(dose))
        result = []
        for target in dates:
            target = stamp(target)
            x, p = self.evolve(x, p, (target - previous).total_seconds() / 86400)
            mean, variance = float(H @ x), max(0.0, float(H @ p @ H))
            result.append({"when": target, "mean": mean, "fresh": float(x[0]),
                           "fatigue_pre": float(x[1]), "low": mean - 1.96 * math.sqrt(variance),
                           "high": mean + 1.96 * math.sqrt(variance)})
            x[1] += self.params["b_fraction"] * self.reference * planned
            previous = target
        return pd.DataFrame(result)

    def results_frame(self) -> pd.DataFrame:
        return pd.DataFrame([{k: v for k, v in r.items() if not isinstance(v, np.ndarray)} |
                             {"smoothed_fresh": float(r["smoothed_x"][0]),
                              "smoothed_fresh_sd": math.sqrt(max(0, float(r["smoothed_p"][0, 0])))}
                             for r in self.records])

WEAK_PRIOR = {"mean": [math.log(2.4), math.log(0.003)], "cov": [[0.8**2, 0.0], [0.0, 1.0]],
              "origin": "configured weak prior; not learned from a population"}

def prior_penalty(params, prior):
    if prior is None:
        return 0.0
    z = np.log([params["half_life_days"], max(params["b_fraction"], 1e-12)]) - np.asarray(prior["mean"])
    return float(0.5 * z @ np.linalg.solve(np.asarray(prior["cov"]), z))

def fit_parameters(workouts, base=None, fields=("half_life_days", "b_fraction"), prior=None, fixed=None, multistart=True):
    base = checked_params(base)
    base.update(fixed or {})
    fields = [k for k in fields if k not in (fixed or {})]
    if len(ordered_sessions(workouts)) < 6:
        raise ValueError("calibration needs at least six sessions; twelve or more are preferable")
    if sum(any(s.estimated_1rm() is not None for s in w.sets) for w in ordered_sessions(workouts)) < 6:
        raise ValueError("calibration needs six sessions with eligible capacity observations")
    if not fields:
        m = StrengthModel(base).run(workouts)
        return {"params": base, "nll": -m.log_likelihood, "success": True, "boundary": []}
    bounds = [(math.log(max(PARAM_BOUNDS[k][0], 1e-6)), math.log(PARAM_BOUNDS[k][1])) for k in fields]
    start = np.array([math.log(max(base[k], math.exp(bounds[i][0]))) for i, k in enumerate(fields)])

    def objective(z):
        p = base | dict(zip(fields, np.exp(z).tolist()))
        try:
            m = StrengthModel(p).run(workouts)
            if not m.records:
                return 1e30
            result = -m.log_likelihood + prior_penalty(p, prior)
            return result if math.isfinite(result) else 1e30
        except (ValueError, np.linalg.LinAlgError, OverflowError):
            return 1e30

    starts = [start]
    if multistart:
        starts += [np.array([(lo + hi) / 2 for lo, hi in bounds]),
                   np.clip(start + 0.6, [b[0] for b in bounds], [b[1] for b in bounds])]
    fits = [minimize(objective, x, method="L-BFGS-B", bounds=bounds, options={"maxiter": 100, "ftol": 1e-8}) for x in starts]
    best = min(fits, key=lambda r: r.fun)
    params = base | dict(zip(fields, np.exp(best.x).tolist()))
    m = StrengthModel(params).run(workouts)
    edge = [k for k, z, (lo, hi) in zip(fields, best.x, bounds) if min(z - lo, hi - z) < 0.02]
    return {"params": params, "nll": -m.log_likelihood, "success": bool(best.success),
            "boundary": edge, "message": str(best.message)}

def calibration_grid(workouts, params, prior=None, points=21, progress=None):
    prior = prior or WEAK_PRIOR
    hs = np.geomspace(*PARAM_BOUNDS["half_life_days"], points)
    bs = np.geomspace(*PARAM_BOUNDS["b_fraction"], points)
    candidates, scores = [], []
    for i, h in enumerate(hs):
        for b in bs:
            p = dict(params, half_life_days=float(h), b_fraction=float(b))
            m = StrengthModel(p).run(workouts)
            candidates.append({"half_life_days": float(h), "b_fraction": float(b)})
            scores.append(m.log_likelihood - prior_penalty(p, prior))
        if progress:
            progress((i + 1) / len(hs))
    weights = np.exp(np.asarray(scores) - logsumexp(scores))
    for c, weight in zip(candidates, weights):
        c["weight"] = float(weight)
    return {"grid": candidates, "training_count": len(ordered_sessions(workouts)),
            "training_hash": data_hash(workouts), "trained_through": ordered_sessions(workouts)[-1].when,
            "prior": prior, "grid_points_per_axis": points,
            "note": "finite log-grid posterior for half-life and dose only; other parameters fixed"}

def with_working_prescription(prediction):
    """Invert WorkoutSet.estimated_1rm for the requested set design."""
    factor = (37.0 - prediction["reps"] - prediction["rir"]) / 36.0
    mean, low, high = (prediction[key] * factor for key in ("mean", "low", "high"))
    if mean <= 0:
        note = "Available capacity is nonpositive; there is no supported working-load target."
    elif low < 0:
        note = "The predictive range reaches below zero; its displayed lower load bound is clipped to zero."
    else:
        note = "Load is derived from available capacity for the selected reps and RIR; it does not model fatigue between sets."
    return prediction | {"prescription": {
        "weight_lb": mean if mean > 0 else None,
        "low_lb": max(0.0, low), "high_lb": max(0.0, high),
        "sets": prediction["count"], "reps": prediction["reps"], "rir": prediction["rir"],
        "note": note,
    }}

def forecast_with_uncertainty(workouts, config, target, reps=5, rir=2, count=1):
    sessions = ordered_sessions(workouts)
    params = checked_params(config.get("params"))
    base = StrengthModel(params).run(sessions)
    result = base.predict_at(target, reps, rir, count)
    cal = config.get("calibration")
    if not cal:
        return with_working_prescription(result | {"uncertainty": "conditional on selected parameters", "components": 1})
    n = cal["training_count"]
    if len(sessions) < n or data_hash(sessions[:n]) != cal["training_hash"]:
        return with_working_prescription(result | {"uncertainty": "calibration history changed; refit to restore parameter uncertainty", "components": 1})
    means, variances, logweights = [], [], []
    for row in cal["grid"]:
        p = params | {k: row[k] for k in ("half_life_days", "b_fraction")}
        m = StrengthModel(p).run(sessions)
        pred = m.predict_at(target, reps, rir, count)
        # Later observations update parameter weights without scoring training data twice.
        # Session position, not a strict timestamp comparison: a newly appended,
        # distinctly labelled session may share the calibration cutoff time.
        first_modeled = len(m.sessions) - len(m.records)
        new_logp = sum(r["log_density"] or 0.0 for r in m.records[max(0, n - first_modeled):])
        means.append(pred["mean"])
        variances.append(pred["variance"])
        logweights.append(math.log(max(row["weight"], 1e-300)) + new_logp)
    weights = np.exp(np.asarray(logweights) - logsumexp(logweights))
    means, variances = np.asarray(means), np.asarray(variances)
    mean = float(weights @ means)
    variance = float(weights @ (variances + (means - mean) ** 2))
    sd = np.sqrt(variances)
    lower, upper = float(np.min(means - 12 * sd)), float(np.max(means + 12 * sd))
    quantile = lambda q: brentq(lambda y: float(weights @ ndtr((y - means) / sd)) - q, lower, upper)
    return with_working_prescription(result | {"mean": mean, "variance": variance, "low": quantile(0.025), "high": quantile(0.975),
                     "uncertainty": "includes half-life/dose grid uncertainty; other assumptions remain fixed",
                     "components": len(weights), "mixture": [{"mean": float(a), "variance": float(b), "weight": float(c)} for a, b, c in zip(means, variances, weights)]})

def profile_half_life(workouts, params, fields=("half_life_days", "b_fraction"), points=15, progress=None):
    rows = []
    for i, h in enumerate(np.geomspace(*PARAM_BOUNDS["half_life_days"], points)):
        fitted = fit_parameters(workouts, params, fields, prior=None, fixed={"half_life_days": float(h)})
        rows.append({"half_life_days": float(h), "nll": fitted["nll"], "b_fraction": fitted["params"]["b_fraction"], "converged": fitted["success"]})
        if progress:
            progress((i + 1) / points)
    frame = pd.DataFrame(rows)
    frame["delta_nll"] = frame.nll - frame.nll.min()
    return frame

def learn_population_prior(cohort, params, points=9):
    """Discrete empirical Bayes: integrate each consenting user's likelihood on a log grid.

    The target user is excluded by the database query. Hyperparameter uncertainty
    is not integrated, which is explicitly reported in the UI and documentation.
    """
    if len(cohort) < 5:
        raise ValueError("at least five other consenting lifters with this lift and 12 sessions are needed")
    z = np.array([[math.log(h), math.log(b)] for h in np.geomspace(*PARAM_BOUNDS["half_life_days"], points)
                  for b in np.geomspace(*PARAM_BOUNDS["b_fraction"], points)])
    loglikes = np.array([[StrengthModel(params | {"half_life_days": math.exp(v[0]), "b_fraction": math.exp(v[1])}).run(history).log_likelihood for v in z] for history in cohort])

    def unpack(v):
        sd = np.exp(v[2:4])
        corr = np.tanh(v[4])
        cov = np.array([[sd[0]**2, corr * sd[0] * sd[1]], [corr * sd[0] * sd[1], sd[1]**2]])
        return np.asarray(v[:2]), cov

    def objective(v):
        mean, cov = unpack(v)
        delta = z - mean
        lp = -0.5 * np.einsum("ij,jk,ik->i", delta, np.linalg.inv(cov), delta)
        lp -= logsumexp(lp)  # a proper finite-grid prior
        return -float(logsumexp(loglikes + lp, axis=1).sum())

    initial = WEAK_PRIOR["mean"] + [math.log(0.8), 0.0, 0.0]
    bounds = [(z[:, 0].min(), z[:, 0].max()), (z[:, 1].min(), z[:, 1].max()),
              (math.log(0.25), math.log(2.0)), (math.log(0.25), math.log(2.0)), (-1.5, 1.5)]
    result = minimize(objective, initial, method="L-BFGS-B", bounds=bounds)
    if not result.success:
        raise ValueError("population fit did not converge; retain the configured prior")
    mean, cov = unpack(result.x)
    return {"mean": mean.tolist(), "cov": cov.tolist(), "origin": "empirical population prior from other consenting lifters",
            "lifters": len(cohort), "hyperparameter_uncertainty_included": False}

def backtest(workouts, params=None, holdout=6, tune=False, fields=("half_life_days", "b_fraction")):
    sessions = ordered_sessions(workouts)
    if holdout < 2 or len(sessions) - holdout < 8:
        raise ValueError("reserve at least eight training sessions and two test sessions")
    prefix = sessions[:-holdout]
    p = checked_params(params)
    if tune:
        # Only this prefix is used to choose parameters. Test responses never tune them.
        p = fit_parameters(prefix, p, fields, prior=WEAK_PRIOR)["params"]
    train_model = StrengthModel(p).run(prefix)
    if train_model.state is None:
        raise ValueError("the training prefix needs an eligible work set")
    full = StrengthModel(p).run(sessions)
    train_obs = [r["observed"] for r in train_model.records if r["observed"] is not None]
    if len(train_obs) < 4:
        raise ValueError("the training prefix needs four sessions with eligible sets")
    baseline_var = max(float(np.var(np.diff(train_obs), ddof=1)), (0.04 * full.reference)**2)
    previous = train_obs[-1]
    ewma = train_obs[0]
    for value in train_obs[1:]:
        ewma = 0.3 * value + 0.7 * ewma
    cutoff = stamp(prefix[-1].when)
    rows = []
    for r in full.records:
        if stamp(r["when"]) <= cutoff or r["observed"] is None or r["predicted"] is None:
            continue
        actual = r["observed"]
        for name, prediction, variance in [("two-state model", r["predicted"], r["prediction_variance"]),
                                          ("last session", previous, baseline_var), ("ewma (0.3)", ewma, baseline_var)]:
            error = actual - prediction
            rows.append({"when": r["when"], "model": name, "observed": actual, "prediction": prediction,
                         "error": error, "covered_95": abs(error) <= 1.96 * math.sqrt(variance),
                         "log_score": -0.5 * (math.log(2 * math.pi * variance) + error**2 / variance)})
        previous, ewma = actual, 0.3 * actual + 0.7 * ewma
    raw = pd.DataFrame(rows)
    if raw.empty:
        raise ValueError("the test sessions contain no eligible observations")
    summary = raw.groupby("model").agg(sessions=("error", "count"), mae=("error", lambda x: np.abs(x).mean()),
                                        rmse=("error", lambda x: np.sqrt(np.mean(x**2))), coverage_95=("covered_95", "mean"), mean_log_score=("log_score", "mean")).reset_index()
    return raw, summary, p

def simulate_lifter(params=None, sessions=36, seed=42, misspecified=False):
    p = checked_params(params)
    rng = np.random.default_rng(seed)
    reference, strength, fatigue = 300.0, 300.0, 0.0
    when = pd.Timestamp("2024-01-01", tz="UTC")
    workouts, truth_rows = [], []
    helper = StrengthModel(p)
    helper.reference = reference
    for i in range(sessions):
        if i:
            dt = float(rng.choice([1, 2, 3, 4, 6]))
            a, q = helper.transition(dt)
            strength, fatigue = a @ np.array([strength, fatigue]) + rng.multivariate_normal([0, 0], q)
            when += pd.Timedelta(days=dt)
        count, reps, rir = int(rng.choice([2, 3, 4, 5])), int(rng.choice([3, 5, 6])), int(rng.choice([0, 1, 2, 3]))
        common = rng.normal(0, reference * p["session_sd_fraction"]) if i else 0.0
        ss = []
        for j in range(count):
            probe = WorkoutSet(1.0, reps, rir)
            eps = rng.normal(0, math.sqrt(probe.variance(reference, p))) if i else 0.0
            extra = (-1.5 * j + (8 if i >= sessions // 2 else 0)) if misspecified and i else 0.0
            y = strength - fatigue + common + eps + extra
            weight = max(1.0, y * (37 - reps - rir) / 36)
            ss.append(WorkoutSet(weight, reps, rir, j + 1))
        workouts.append(Workout(when.isoformat(), "demo bench press", ss, f"synthetic session {i+1}", source="demo"))
        truth_rows.append({"when": when.isoformat(), "fresh_truth": strength, "fatigue_pre_truth": fatigue, "capacity_truth": strength - fatigue})
        fatigue += p["b_fraction"] * reference * sum(s.dose(reference, p) for s in ss)
    return workouts, pd.DataFrame(truth_rows)

def simulation_recovery(runs=5, sessions=36, misspecified=False, progress=None):
    rows = []
    truth_params = dict(DEFAULT_PARAMS, half_life_days=2.0, b_fraction=0.003)
    for i in range(runs):
        history, actual = simulate_lifter(truth_params, sessions, 1440 + i, misspecified)
        fitted = fit_parameters(history, DEFAULT_PARAMS, prior=None)
        model = StrengthModel(fitted["params"]).run(history)
        row = model.records[-1]
        sd = math.sqrt(row["filtered_p"][0, 0])
        error = row["fresh"] - actual.iloc[-1].fresh_truth
        rows.append({"run": i + 1, "half_life_truth": 2.0, "half_life_fit": fitted["params"]["half_life_days"],
                     "b_truth": 0.003, "b_fit": fitted["params"]["b_fraction"], "fresh_error_lb": error,
                     "conditional_fresh_95_covers": abs(error) <= 1.96 * sd, "converged": fitted["success"],
                     "boundary": ", ".join(fitted["boundary"])})
        if progress:
            progress((i + 1) / runs)
    return pd.DataFrame(rows)
