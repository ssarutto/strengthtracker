import hashlib
import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from tracker import models as db, services as svc
from tracker.domain import model as dm

class Command(BaseCommand):
    help = "Restore a Streamlit/Django JSON export into an existing EMPTY account; dry-run unless --commit."
    def add_arguments(self, parser):
        parser.add_argument("source")
        parser.add_argument("--username", required=True)
        parser.add_argument("--commit", action="store_true")
    def handle(self, *args, **opts):
        path = Path(opts["source"])
        if not path.is_file() or path.stat().st_size > 100 * 1024 * 1024:
            raise CommandError("Provide a JSON export no larger than 100 MB.")
        content = path.read_bytes()
        raw = json.loads(content)
        if raw.get("internal_unit") != "lb":
            raise CommandError("Only pound-internal StrengthTracker archives are supported.")
        try:
            with transaction.atomic():
                user = db.User.objects.select_for_update().get(username__iexact=opts["username"])
                checksum = hashlib.sha256(content).hexdigest()
                if db.LegacyImport.objects.filter(source_hash=checksum, legacy_user_id=-user.pk).exists():
                    self.stdout.write("This archive was already restored to this account.")
                    return
                if db.Workout.objects.filter(lift__user=user).exists() or db.ModelConfig.objects.filter(lift__user=user).exists() or db.Forecast.objects.filter(lift__user=user).exists():
                    raise CommandError("Destination account must be empty. No existing history or configuration is overwritten.")
                history = dm.ordered_sessions([svc.from_dict(w) for w in raw.get("workouts", [])])
                for w in history:
                    lift, _ = db.Lift.objects.get_or_create(user=user, normalized_name=w.lift.casefold(), defaults={"name": w.lift})
                    svc.write_workout(lift, w)
                for item in raw.get("configs", []):
                    name = dm.clean_name(item["lift"])
                    lift, _ = db.Lift.objects.get_or_create(user=user, normalized_name=name.casefold(), defaults={"name": name})
                    config = item["config"]
                    compatible = config.get("model_version") == dm.MODEL_VERSION
                    db.ModelConfig.objects.update_or_create(lift=lift, defaults={"params": dm.checked_params(config.get("params")) if compatible else dm.DEFAULT_PARAMS,
                        "calibration": config.get("calibration", {}) if compatible else {}, "legacy_params": config.get("legacy_params", {}) if compatible else config})
                # Forecast archives identify lifts by the old id; map via exported workouts.
                old_names = {w.get("lift_id"): w["lift"] for w in raw.get("workouts", [])}
                for item in raw.get("forecasts", []):
                    name = old_names.get(item["lift_id"])
                    if not name:
                        raise CommandError("An archived forecast has no lift mapping; use the SQLite migration instead.")
                    lift = db.Lift.objects.get(user=user, normalized_name=name.casefold())
                    forecast = db.Forecast.objects.create(lift=lift, target_at=dm.stamp(item["target_at"]).to_pydatetime(), snapshot=item["snapshot"])
                    db.Forecast.objects.filter(pk=forecast.pk).update(issued_at=dm.stamp(item["issued_at"]).to_pydatetime())
                profile = raw.get("profile", {})
                if profile.get("display_unit") in ("lb", "kg"):
                    user.display_unit = profile["display_unit"]
                if profile.get("timezone"):
                    dm.ZoneInfo(profile["timezone"])
                    user.timezone = profile["timezone"]
                user.data_version += 1
                user.pool_opt_in = False
                user.save(update_fields=["data_version", "timezone", "display_unit", "pool_opt_in"])
                db.LegacyImport.objects.create(source_hash=checksum, legacy_user_id=-user.pk, user=user, metadata={"source_name": path.name, "kind": "json archive"})
                if not opts["commit"]:
                    transaction.set_rollback(True)
        except (db.User.DoesNotExist, KeyError, ValueError, TypeError) as exc:
            raise CommandError(f"Archive validation failed: {exc}") from exc
        self.stdout.write(("COMMITTED " if opts["commit"] else "DRY RUN; rolled back ") + f"{len(history)} sessions.")
