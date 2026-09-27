"""Owner-scoped reads and transactional, idempotent workout mutations."""
import hashlib
import json
import math
import re
import uuid
from dataclasses import asdict
from datetime import datetime, date
import numpy as np
import pandas as pd
from django.db import transaction
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from . import models as db
from .domain import model as dm
from .errors import Conflict

def clean_json(value):
    if isinstance(value, dict):
        return {str(k): clean_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [clean_json(v) for v in value]
    if isinstance(value, np.generic):
        return clean_json(value.item())
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value

def digest(value):
    return hashlib.sha256(json.dumps(clean_json(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def idempotency_key(request):
    value = request.headers.get("Idempotency-Key", "").strip()
    if not 8 <= len(value) <= 100:
        raise ValidationError({"detail": "Supply an Idempotency-Key header of 8–100 characters."})
    return value

def lift_for(user, pk):
    return get_object_or_404(db.Lift, pk=pk, user=user)

def to_domain(row):
    return dm.Workout(when=dm.stamp(row.performed_at).isoformat(), lift=row.lift.name,
        sets=[dm.WorkoutSet(s.weight, s.reps, s.rir, s.set_number, s.set_type, s.include_in_estimate) for s in row.sets.all()],
        notes=row.notes, session_tag=row.session_tag, id=row.pk, lift_id=row.lift_id,
        version=row.version, source=row.source, local_date=str(row.local_date))

def from_dict(value):
    return dm.Workout(**(value | {"sets": [dm.WorkoutSet(**s) for s in value["sets"]]})).validate()

def workouts(user, lift_id=None):
    qs = db.Workout.objects.filter(lift__user=user, deleted_at__isnull=True).select_related("lift").prefetch_related("sets")
    if lift_id is not None:
        qs = qs.filter(lift_id=lift_id)
    return [to_domain(row) for row in qs]

def configuration(lift):
    config, _ = db.ModelConfig.objects.get_or_create(lift=lift)
    return {"params": dm.checked_params(config.params), "calibration": config.calibration,
            "version": config.version, "legacy_params": config.legacy_params, "model_version": dm.MODEL_VERSION}

class Repository:
    """Adapter preserves export and prospective-score functions without SQLAlchemy."""
    def get_workouts(self, user_id, lift_id=None):
        return workouts(user_id, lift_id)
    def get_lifts(self, user_id):
        return list(db.Lift.objects.filter(user_id=user_id).values("id", "name", "pool_group"))
    def profile(self, user_id):
        return db.User.objects.values("id", "username", "display_unit", "timezone", "pool_opt_in", "data_version").get(pk=user_id)
    def load_config(self, user_id, lift_id):
        return configuration(lift_for(user_id, lift_id))
    def forecasts(self, user_id, lift_id=None):
        qs = db.Forecast.objects.filter(lift__user_id=user_id)
        if lift_id is not None:
            qs = qs.filter(lift_id=lift_id)
        return clean_json(list(qs.values("id", "lift_id", "issued_at", "target_at", "snapshot")))

def begin_operation(user, key, kind, payload):
    # Every history writer locks this same row, including imports and undo.
    locked = db.User.objects.select_for_update().get(pk=user.pk)
    hashed = digest({"kind": kind, "payload": payload})
    previous = db.Operation.objects.filter(user=user, key=key).first()
    if previous:
        if previous.request_hash != hashed:
            raise Conflict("This idempotency key was already used for a different request.")
        return locked, previous, False
    operation = db.Operation.objects.create(user=user, key=key, kind=kind, request_hash=hashed)
    return locked, operation, True

def finish_operation(user, operation, result):
    user.data_version += 1
    user.save(update_fields=["data_version"])
    operation.result = clean_json(result | {"operation_id": operation.id, "data_version": user.data_version})
    operation.save(update_fields=["result"])
    return operation.result

def snapshot(row):
    return clean_json(asdict(to_domain(row))) | {"deleted_at": clean_json(row.deleted_at)}

def write_workout(lift, value, row=None):
    value.validate()
    if row is None:
        row = db.Workout(lift=lift, version=1)
    else:
        row.version += 1
    row.lift = lift
    row.performed_at = dm.stamp(value.when).to_pydatetime()
    row.local_date = date.fromisoformat(value.local_date)
    row.session_tag, row.notes, row.source = value.session_tag, value.notes, value.source
    row.deleted_at = None
    row.save()
    row.sets.all().delete()
    db.WorkoutSet.objects.bulk_create([db.WorkoutSet(workout=row, **asdict(s)) for s in value.sets], batch_size=1000)
    return row

def workout_timestamp(value, user_timezone, existing=None):
    """Interpret a manual date at local midnight; retain timestamp inputs for older clients."""
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        date.fromisoformat(value)
        if existing and str(existing.local_date) == value:
            return dm.stamp(existing.performed_at)
        try:
            return dm.stamp(value, user_timezone)
        except ValueError as exc:
            raise ValueError("Local midnight is ambiguous or does not exist on this date in your timezone. Choose another date.") from exc
    return dm.stamp(value, user_timezone)

@transaction.atomic
def save_workout(user, payload, key, workout_id=None):
    locked, operation, new = begin_operation(user, key, "edit" if workout_id else "create", {"id": workout_id, **payload})
    if not new:
        return operation.result
    lift = lift_for(user, payload["lift_id"])
    row = None
    if workout_id:
        row = get_object_or_404(db.Workout.objects.select_related("lift").prefetch_related("sets"), pk=workout_id, lift__user=user, deleted_at__isnull=True)
        if payload.get("version") != row.version:
            raise Conflict("This session changed on another device. Reload it before saving.")
    when = workout_timestamp(payload["performed_at"], user.timezone, row)
    factor = dm.LB_PER_KG if payload["unit"] == "kg" else 1
    value = dm.Workout(when.isoformat(), lift.name,
        [dm.WorkoutSet(**(s | {"weight": s["weight"] * factor})) for s in payload["sets"]],
        payload["notes"], payload["session_tag"], local_date=str(when.tz_convert(user.timezone).date())).validate()
    duplicates = db.Workout.objects.filter(lift=lift, performed_at=when.to_pydatetime(), session_tag=value.session_tag, deleted_at__isnull=True)
    if row:
        duplicates = duplicates.exclude(pk=row.pk)
    if duplicates.exists():
        raise Conflict("A session already exists for this lift, date, and label. Edit it or choose a distinct label.")
    before = snapshot(row) if row else None
    receipts = list(db.ImportReceipt.objects.filter(workout=row).values_list("fingerprint", flat=True)) if row else []
    changed = row and value.fingerprint() != to_domain(row).fingerprint()
    if changed:
        db.ImportReceipt.objects.filter(workout=row).delete()
    row = write_workout(lift, value, row)
    db.Revision.objects.create(operation=operation, workout=row, before=before, after_version=row.version, receipts_before=receipts)
    return finish_operation(locked, operation, {"workout_id": row.pk, "version": row.version})

@transaction.atomic
def delete_workout(user, workout_id, version, key):
    locked, operation, new = begin_operation(user, key, "delete", {"id": workout_id, "version": version})
    if not new:
        return operation.result
    row = get_object_or_404(db.Workout.objects.select_related("lift").prefetch_related("sets"), pk=workout_id, lift__user=user, deleted_at__isnull=True)
    if row.version != version:
        raise Conflict()
    before = snapshot(row)
    receipts = list(db.ImportReceipt.objects.filter(workout=row).values_list("fingerprint", flat=True))
    db.ImportReceipt.objects.filter(workout=row).delete()
    row.deleted_at, row.version = timezone.now(), row.version + 1
    row.save(update_fields=["deleted_at", "version"])
    db.Revision.objects.create(operation=operation, workout=row, before=before, after_version=row.version, receipts_before=receipts)
    return finish_operation(locked, operation, {"deleted": row.pk})

@transaction.atomic
def undo(user, operation_id, key):
    locked, operation, new = begin_operation(user, key, "undo", {"operation_id": str(operation_id)})
    if not new:
        return operation.result
    target = get_object_or_404(db.Operation, pk=operation_id, user=user)
    if target.undone or target.kind == "undo":
        raise Conflict("This operation cannot be undone again.")
    revisions = list(target.revisions.select_related("workout__lift").order_by("-id"))
    if not revisions:
        raise Conflict("This operation has no workout changes to undo.")
    for rev in revisions:
        if rev.workout.version != rev.after_version:
            raise Conflict("A session changed after this operation; undo would overwrite that edit.")
        if rev.before and not rev.before.get("deleted_at"):
            clash = db.Workout.objects.filter(lift_id=rev.before["lift_id"], performed_at=dm.stamp(rev.before["when"]).to_pydatetime(),
                session_tag=rev.before["session_tag"], deleted_at__isnull=True).exclude(pk=rev.workout_id)
            if clash.exists():
                raise Conflict("Undo conflicts with a newer session at the same time and label.")
    for rev in revisions:
        row = rev.workout
        db.ImportReceipt.objects.filter(workout=row).delete()
        if rev.before is None:
            row.version += 1
            row.deleted_at = timezone.now()
            row.save(update_fields=["version", "deleted_at"])
        else:
            data = dict(rev.before)
            deleted = data.pop("deleted_at", None)
            restored = write_workout(lift_for(user, data["lift_id"]), from_dict(data), row)
            if deleted:
                restored.deleted_at = dm.stamp(deleted).to_pydatetime()
                restored.save(update_fields=["deleted_at"])
            for fp in rev.receipts_before:
                conflict = db.ImportReceipt.objects.filter(user=user, fingerprint=fp).exclude(workout=row).exists()
                if conflict:
                    raise Conflict("Undo conflicts with a later import.")
                db.ImportReceipt.objects.get_or_create(user=user, fingerprint=fp, defaults={"workout": row})
    target.undone = True
    target.save(update_fields=["undone"])
    return finish_operation(locked, operation, {"undone": str(target.id), "sessions": len(revisions)})

@transaction.atomic
def commit_import(user, preview_id, policy, key):
    locked, operation, new = begin_operation(user, key, "import", {"preview_id": str(preview_id), "policy": policy})
    if not new:
        return operation.result
    preview = get_object_or_404(db.ImportPreview, pk=preview_id, user=user)
    if preview.errors:
        raise ValueError("Fix all preview errors before importing.")
    if (timezone.now() - preview.created_at).total_seconds() > 48 * 3600:
        raise Conflict("Preview expired. Parse the upload again.")
    if preview.data_version != locked.data_version:
        raise Conflict("Workout history changed since preview. Review a fresh preview before committing.")
    if policy not in ("skip", "merge", "replace"):
        raise ValueError("Choose skip, merge or replace.")
    counts = {"created": 0, "merged": 0, "replaced": 0, "skipped": 0}
    for data in preview.workouts:
        value = from_dict(data)
        fingerprint = value.fingerprint()
        if db.ImportReceipt.objects.filter(user=user, fingerprint=fingerprint, workout__deleted_at__isnull=True).exists():
            counts["skipped"] += 1
            continue
        lift, _ = db.Lift.objects.get_or_create(user=user, normalized_name=value.lift.casefold(), defaults={"name": value.lift})
        row = db.Workout.objects.filter(lift=lift, performed_at=dm.stamp(value.when).to_pydatetime(), session_tag=value.session_tag,
            deleted_at__isnull=True).select_related("lift").prefetch_related("sets").first()
        if row and (policy == "skip" or to_domain(row).fingerprint() == fingerprint):
            counts["skipped"] += 1
            continue
        before = snapshot(row) if row else None
        receipts = list(db.ImportReceipt.objects.filter(workout=row).values_list("fingerprint", flat=True)) if row else []
        if row and policy == "merge":
            old = to_domain(row)
            value.sets = old.sets + value.sets
            value.notes = "\n".join(dict.fromkeys(n for n in [old.notes, value.notes] if n))
            counts["merged"] += 1
        elif row:
            db.ImportReceipt.objects.filter(workout=row).delete()
            counts["replaced"] += 1
        else:
            counts["created"] += 1
        value.source = "spreadsheet"
        row = write_workout(lift, value, row)
        db.Revision.objects.create(operation=operation, workout=row, before=before, after_version=row.version, receipts_before=receipts)
        db.ImportReceipt.objects.get_or_create(user=user, fingerprint=fingerprint, defaults={"workout": row})
    return finish_operation(locked, operation, counts)
