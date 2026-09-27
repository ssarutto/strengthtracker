from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from tracker import models as db, services as svc
from tracker.domain import model as dm

class Command(BaseCommand):
    help = "Add explicitly synthetic sessions to an existing empty demo lift. Never creates credentials."
    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--sessions", type=int, default=36)
    def handle(self, *args, **opts):
        if not 12 <= opts["sessions"] <= 120:
            raise CommandError("Choose 12–120 sessions.")
        try:
            with transaction.atomic():
                user = db.User.objects.select_for_update().get(username__iexact=opts["username"])
                name = "demo bench press"
                lift, _ = db.Lift.objects.get_or_create(user=user, normalized_name=name, defaults={"name": name})
                if db.Workout.objects.filter(lift=lift).exists():
                    raise CommandError("Demo lift already has history; nothing was changed.")
                history, _ = dm.simulate_lifter(sessions=opts["sessions"])
                for w in history:
                    svc.write_workout(lift, w)
                user.data_version += 1
                user.save(update_fields=["data_version"])
        except db.User.DoesNotExist:
            raise CommandError("Register the account in the app first.") from None
        self.stdout.write(f"Added {len(history)} SYNTHETIC sessions to {name}.")
