"""Explicit, transactional copy from a Streamlit SQLite backup. Never writes the source."""
import base64
import hashlib
import json
import sqlite3
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from tracker import models as db, services as svc
from tracker.domain import model as dm

class Command(BaseCommand):
    help = "Copy a Streamlit SQLite backup into this NEW Django database. Dry run unless --commit."
    def add_arguments(self, parser):
        parser.add_argument("source")
        parser.add_argument("--commit", action="store_true")
    def handle(self, *args, **options):
        path = Path(options["source"]).resolve()
        if not path.is_file():
            raise CommandError("Provide a closed SQLite backup file, not a live database.")
        from django.conf import settings
        if str(path) == str(Path(settings.DATABASES["default"]["NAME"]).resolve()):
            raise CommandError("Source and destination must be different databases.")
        source_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"users", "lifts", "workouts", "sets"} <= tables:
                raise CommandError("This does not look like a StrengthTracker SQLite backup.")
            source = {t: [dict(r) for r in conn.execute(f'SELECT * FROM "{t}"')] for t in
                ["users", "lifts", "workouts", "sets", "model_params", "forecasts"] if t in tables}
        finally:
            conn.close()
        counts = {"users": 0, "sessions": 0, "sets": 0, "already_imported": 0}
        try:
            with transaction.atomic():
                for old in source["users"]:
                    if db.LegacyImport.objects.filter(source_hash=source_hash, legacy_user_id=old["id"]).exists():
                        counts["already_imported"] += 1
                        continue
                    username = str(old["username"]).strip().lower()
                    if db.User.objects.filter(username__iexact=username).exists():
                        raise CommandError(f"Username collision: {username}. No accounts were merged; use a fresh destination.")
                    iterations = int(old.get("password_iterations") or 100000)
                    raw_hash = bytes.fromhex(old["password_hash"])
                    if len(raw_hash) != 32 or iterations < 1 or iterations > 10_000_000 or "$" in old["salt"]:
                        raise CommandError("Unsupported legacy password encoding.")
                    password = f"pbkdf2_sha256${iterations}${old['salt']}${base64.b64encode(raw_hash).decode()}"
                    user = db.User.objects.create(username=username, password=password,
                        display_unit=old.get("display_unit") or "lb", timezone=old.get("timezone") or "UTC",
                        pool_opt_in=False, recovery_digest=old.get("recovery_hash") or "")
                    # Sharing requires fresh consent in the new application.
                    lifts = {}
                    for lift in source["lifts"]:
                        if lift["user_id"] != old["id"]:
                            continue
                        name = dm.clean_name(lift["name"])
                        new, _ = db.Lift.objects.get_or_create(user=user, normalized_name=name.casefold(), defaults={"name": name, "pool_group": lift.get("pool_group") or ""})
                        lifts[lift["id"]] = new
                    records = []
                    for workout in source["workouts"]:
                        if workout["user_id"] != old["id"] or workout.get("deleted"):
                            continue
                        if workout["lift_id"] not in lifts:
                            raise CommandError("Legacy workout/lift ownership mismatch; no changes committed.")
                        sets = []
                        for s in sorted((s for s in source["sets"] if s["workout_id"] == workout["id"]), key=lambda s: s["set_number"]):
                            if s.get("user_id", old["id"]) != old["id"]:
                                raise CommandError("Legacy set ownership mismatch; no changes committed.")
                            rir = s.get("rir_value", s.get("rir")) if s.get("rir_known", True) else None
                            sets.append(dm.WorkoutSet(s["weight"], s["reps"], rir, s["set_number"], s.get("set_type") or "work", bool(s.get("include_in_estimate", True))))
                        value = dm.Workout(workout.get("performed_at") or str(workout["date"]), lifts[workout["lift_id"]].name, sets,
                            workout.get("notes") or "", workout.get("session_tag") or "daily", lift_id=lifts[workout["lift_id"]].pk,
                            source="legacy migration", local_date=str(workout["date"])[:10]).validate()
                        records.append(value)
                    # Older versions allowed duplicate daily records; coalesce before imposing the new uniqueness constraint.
                    for value in dm.ordered_sessions(records):
                        svc.write_workout(db.Lift.objects.get(pk=value.lift_id), value)
                        counts["sessions"] += 1
                        counts["sets"] += len(value.sets)
                    for cfg in source.get("model_params", []):
                        if cfg["user_id"] != old["id"]:
                            continue
                        if cfg["lift_id"] not in lifts:
                            raise CommandError("Legacy configuration ownership mismatch.")
                        raw = json.loads(cfg["params"])
                        compatible = raw.get("model_version") == dm.MODEL_VERSION
                        db.ModelConfig.objects.update_or_create(lift=lifts[cfg["lift_id"]], defaults={
                            "params": dm.checked_params(raw.get("params")) if compatible else dm.DEFAULT_PARAMS,
                            "calibration": raw.get("calibration", {}) if compatible else {}, "legacy_params": raw})
                    for forecast in source.get("forecasts", []):
                        if forecast["user_id"] != old["id"]:
                            continue
                        if forecast["lift_id"] not in lifts:
                            raise CommandError("Legacy forecast ownership mismatch.")
                        snap = json.loads(forecast["snapshot"])
                        new = db.Forecast.objects.create(lift=lifts[forecast["lift_id"]], target_at=dm.stamp(forecast["target_at"]).to_pydatetime(), snapshot=snap)
                        db.Forecast.objects.filter(pk=new.pk).update(issued_at=dm.stamp(forecast["issued_at"]).to_pydatetime())
                    db.LegacyImport.objects.create(source_hash=source_hash, legacy_user_id=old["id"], user=user,
                        metadata={"source_name": path.name, "lift_ids": {str(k): v.pk for k, v in lifts.items()},
                                  "note": "Active history copied; old undo journal, deleted sessions, and import receipts remain in source backup."})
                    counts["users"] += 1
                if not options["commit"]:
                    transaction.set_rollback(True)
        except (ValueError, KeyError, TypeError) as exc:
            raise CommandError(f"Legacy backup validation failed: {exc}") from exc
        self.stdout.write(("COMMITTED " if options["commit"] else "DRY RUN; rolled back ") + json.dumps(counts))
