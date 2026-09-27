"""Durable database queue. Run `python manage.py runworker` separately from HTTP."""
import logging
from dataclasses import asdict
from django.conf import settings
from django.db import transaction, close_old_connections
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException
from . import models as db, services as svc
from .domain import model as dm, importing as imp
from .errors import Conflict

LOG = logging.getLogger(__name__)
ANALYSIS_KINDS = {"forecast", "calibrate", "profile", "backtest", "simulation", "projection"}
FIT_FIELDS = {"half_life_days", "b_fraction", "strength_rw_sd_fraction", "fatigue_stationary_sd_fraction", "session_sd_fraction", "set_sd_fraction", "rir_sd_reps"}

@transaction.atomic
def enqueue(user, kind, payload, key):
    db.User.objects.select_for_update().get(pk=user.pk)
    old = db.Job.objects.filter(user=user, key=key).first()
    if old:
        if old.kind != kind or svc.digest(old.payload) != svc.digest(payload):
            raise Conflict("This job key was used with different inputs. Use a new key after changing inputs.")
        return old
    if db.Job.objects.filter(user=user, status__in=["queued", "running"]).count() >= 4:
        raise ValueError("Wait for your existing jobs to finish (maximum four pending jobs).")
    job = db.Job.objects.create(user=user, key=key, kind=kind, payload=svc.clean_json(payload))
    if settings.JOBS_EAGER:
        transaction.on_commit(lambda: run_job(job.pk))
    return job

def analysis_payload(user, lift_id, kind, options):
    if kind not in ANALYSIS_KINDS:
        raise ValueError("Unknown analysis kind.")
    lift = svc.lift_for(user, lift_id)
    history = svc.workouts(user, lift.pk)
    if kind != "simulation" and not history:
        raise ValueError("Log a session for this lift first.")
    config = svc.configuration(lift)
    fields = options.get("fields", ["half_life_days", "b_fraction"])
    if not isinstance(fields, list) or not fields or len(set(fields)) != len(fields) or not set(fields) <= FIT_FIELDS:
        raise ValueError("Select distinct, supported calibration fields.")
    options = {**options, "fields": fields}
    for name in ("population", "tune", "misspecified"):
        if name in options and not isinstance(options[name], bool):
            raise ValueError(f"{name} must be true or false.")
    for name, lo, hi, default in [("points", 7, 21, 11), ("holdout", 2, 100, 6), ("runs", 1, 100, 5), ("sessions", 12, 120, 36)]:
        options[name] = dm.finite_number(options.get(name, default), name, lo, hi, integer=True)
    if kind in ("calibrate", "profile", "backtest") and len(history) > 2000:
        raise ValueError("Calibration/diagnostics currently support up to 2,000 lift sessions. Full history is retained; raise the worker limit after resource testing.")
    if kind == "forecast":
        target = dm.stamp(options.get("target"), user.timezone)
        if not dm.utcnow() < target <= dm.utcnow() + dm.pd.Timedelta(days=365):
            raise ValueError("Choose a forecast time in the next 365 days.")
        options["target"] = target.isoformat()
        options["reps"] = dm.finite_number(options.get("reps", 5), "reps", 1, 10, True)
        options["rir"] = dm.finite_number(options.get("rir", 2), "rir", 0, 4)
        options["count"] = dm.finite_number(options.get("count", 1), "count", 1, 100, True)
        if options["reps"] + options["rir"] > 10:
            raise ValueError("Forecast sets require reps + RIR ≤ 10.")
        options["session_tag"] = dm.clean_name(options.get("session_tag", "daily"))
    if kind == "projection":
        options["count"] = dm.finite_number(options.get("count", 12), "count", 1, 52, True)
        options["interval_days"] = dm.finite_number(options.get("interval_days", 3), "interval", 0.25, 30)
        if options.get("dose") is not None:
            options["dose"] = dm.finite_number(options["dose"], "dose", 0, 10000)
    return {"lift_id": lift.pk, "history_hash": dm.data_hash(history), "config": config, "options": options}

def current_analysis(job):
    lift = svc.lift_for(job.user, job.payload["lift_id"])
    history = svc.workouts(job.user, lift.pk)
    if dm.data_hash(history) != job.payload["history_hash"]:
        raise Conflict("History changed after this job was requested. Run it again.")
    if svc.configuration(lift)["version"] != job.payload["config"]["version"]:
        raise Conflict("Model settings changed after this job was requested. Run it again.")
    return lift, history

def analyze(job, progress):
    lift, history = current_analysis(job)
    config, options = job.payload["config"], job.payload["options"]
    params = config["params"]
    if job.kind == "forecast":
        prediction = dm.forecast_with_uncertainty(history, config, options["target"], options["reps"], options["rir"], options["count"])
        return {"prediction": prediction, "training_hash": dm.data_hash(history), "training_through": dm.ordered_sessions(history)[-1].when,
                "config": config, "timezone": job.user.timezone, "session_tag": options["session_tag"], "model_version": dm.MODEL_VERSION}
    if job.kind == "calibrate":
        prior = dm.WEAK_PRIOR
        if options.get("population"):
            if not job.user.pool_opt_in:
                raise ValueError("Enable population sharing in your profile before opting into population calibration.")
            cutoff = dm.stamp(history[-1].when)
            candidates = db.Lift.objects.filter(user__pool_opt_in=True, normalized_name=lift.normalized_name).exclude(user=job.user)
            cohort = []
            for other in candidates:
                rows = [w for w in svc.workouts(other.user_id, other.pk) if dm.stamp(w.when) <= cutoff]
                if sum(any(s.estimated_1rm() is not None for s in w.sets) for w in rows) >= 12:
                    cohort.append(rows)
            prior = dm.learn_population_prior(cohort, params)
        fit = dm.fit_parameters(history, params, options["fields"], prior=prior)
        progress(0.15)
        grid = dm.calibration_grid(history, fit["params"], prior, points=options["points"], progress=lambda p: progress(.15 + .8 * p))
        return {"fit": fit, "calibration": grid, "prior": prior}
    if job.kind == "profile":
        return {"rows": dm.profile_half_life(history, params, options["fields"], options["points"], progress).to_dict("records")}
    if job.kind == "backtest":
        # Never start a held-out test with parameters fitted to the whole history.
        rows, summary, chosen = dm.backtest(history, dm.DEFAULT_PARAMS, options["holdout"], bool(options.get("tune", True)), options["fields"])
        return {"rows": rows.to_dict("records"), "summary": summary.to_dict("records"), "params": chosen,
                "note": "Chronological holdout, conditional on observed set design; not a precommitted prospective trial."}
    if job.kind == "projection":
        model = dm.StrengthModel(params).run(history)
        if model.state is None:
            raise ValueError("An eligible work set is required for projections.")
        start = max(dm.utcnow(), model.last_date)
        dates = [start + dm.pd.Timedelta(days=options["interval_days"] * (i + 1)) for i in range(options["count"])]
        return {"rows": model.project(dates, options.get("dose")).to_dict("records"),
                "note": "Fixed fresh-strength mean; assumed future session stress; conditional parameter uncertainty only."}
    return {"rows": dm.simulation_recovery(options["runs"], options["sessions"], bool(options.get("misspecified", False)), progress).to_dict("records"),
            "note": "Synthetic parameter recovery, not validation of individual physiology."}

def parse_upload(job, progress):
    upload = get_object_or_404(db.Upload, pk=job.payload["upload_id"], user=job.user)
    with upload.file.open("rb") as f:
        content = f.read()
    configs = job.payload["sheets"]
    if not configs or len(configs) > 30 or len({c["sheet"] for c in configs}) != len(configs):
        raise ValueError("Choose 1–30 distinct sheets.")
    version = db.User.objects.get(pk=job.user_id).data_version
    plans = []
    seen = set()
    values, errors, warnings, rows, total_sets = [], [], [], 0, 0
    for index, cfg in enumerate(configs):
        if cfg["sheet"] not in upload.sheets:
            raise ValueError("The selected sheet does not exist in this upload.")
        frame = imp.read_sheet(content, upload.name, cfg["sheet"], cfg.get("header_row"), cfg.get("last_row", 0))
        mapping = cfg.get("mapping") or imp.infer_columns(frame.columns)
        if any(v and v not in frame.columns for v in mapping.values()):
            raise ValueError("A mapped column does not exist in the selected sheet.")
        allowed = {"unit", "tz", "date_order", "fill_context", "decimal_comma", "wide", "default_rir", "lift_aliases"}
        kwargs = {k: v for k, v in cfg.items() if k in allowed}
        for name in ("fill_context", "decimal_comma", "wide"):
            if name in kwargs and not isinstance(kwargs[name], bool):
                raise ValueError(f"{name} must be true or false.")
        if kwargs.get("default_rir") is not None:
            kwargs["default_rir"] = dm.finite_number(kwargs["default_rir"], "default rir", 0, 10)
        if "lift_aliases" in kwargs and (not isinstance(kwargs["lift_aliases"], dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in kwargs["lift_aliases"].items())):
            raise ValueError("Lift aliases must map source names to destination names.")
        kwargs.setdefault("tz", job.user.timezone)
        kwargs.setdefault("unit", job.user.display_unit)
        if kwargs["unit"] not in ("lb", "kg") or kwargs.get("date_order", "unambiguous") not in ("unambiguous", "day/month", "month/day"):
            raise ValueError("Choose valid unit and date-order options.")
        dm.ZoneInfo(kwargs["tz"])
        plan = imp.parse_sheet(frame, mapping, **kwargs)
        rows += plan.source_rows
        errors.extend(plan.errors)
        warnings.extend(plan.warnings)
        for w in plan.workouts:
            fp = w.fingerprint()
            if fp not in seen:
                seen.add(fp)
                values.append(w)
                total_sets += len(w.sets)
        if total_sets > dm.MAX_IMPORT_SETS:
            raise ValueError("Split uploads with more than 250,000 expanded sets.")
        progress((index + 1) / len(configs) * .85)
    values = dm.ordered_sessions(values)
    for w in values:
        try:
            w.validate()
        except ValueError as exc:
            errors.append({"sheet": "combined sheets", "row": 0, "error": str(exc)})
    existing = {(w.lift.casefold(), w.when, w.session_tag): w for w in svc.workouts(job.user)}
    conflicts = sum((w.lift.casefold(), w.when, w.session_tag) in existing for w in values)
    summary = {"source_rows": rows, "sessions": len(values), "sets": total_sets, "conflicts": conflicts,
               "errors": len(errors), "chronological": True}
    preview = db.ImportPreview.objects.create(user=job.user, upload=upload, workouts=svc.clean_json([asdict(w) for w in values]),
        errors=svc.clean_json(errors), warnings=list(dict.fromkeys(warnings)), summary=summary, data_version=version)
    return {"preview_id": str(preview.pk), "summary": summary, "warnings": preview.warnings[:100], "errors": preview.errors[:100],
            "sessions": [{"when": w.when, "lift": w.lift, "session_tag": w.session_tag, "sets": len(w.sets), "first_set": asdict(w.sets[0])} for w in values[:100]],
            "note": "First 100 sessions/errors displayed; all rows are validated. Any error blocks the whole import."}

def run_job(job_id):
    now = timezone.now()
    # Atomic compare-and-swap claim works on both SQLite and PostgreSQL.
    claimed = db.Job.objects.filter(pk=job_id, status="queued").update(status="running", started_at=now, heartbeat_at=now)
    if not claimed:
        return False
    job = db.Job.objects.select_related("user").get(pk=job_id)
    def progress(value):
        db.Job.objects.filter(pk=job.pk, status="running").update(progress=float(value), heartbeat_at=timezone.now())
    try:
        if job.kind in ANALYSIS_KINDS:
            result = analyze(job, progress)
        elif job.kind == "import_preview":
            result = parse_upload(job, progress)
        elif job.kind == "import_commit":
            result = svc.commit_import(job.user, job.payload["preview_id"], job.payload["policy"], "commit:" + str(job.pk))
        else:
            raise ValueError("Unknown job kind.")
        db.Job.objects.filter(pk=job.pk).update(status="succeeded", progress=1, result=svc.clean_json(result), finished_at=timezone.now())
    except Exception as exc:
        safe = str(exc) if isinstance(exc, (ValueError, APIException)) else "Job failed unexpectedly. Check server logs, then retry."
        LOG.exception("Job %s (%s) failed", job.pk, job.kind)
        db.Job.objects.filter(pk=job.pk).update(status="failed", error=safe[:2000], finished_at=timezone.now())
    return True
