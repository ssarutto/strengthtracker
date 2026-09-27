from django.core.management.base import BaseCommand, CommandError
from tracker.models import Job

class Command(BaseCommand):
    help = "Explicitly recover an interrupted job after stopping its worker. Import commits are idempotent."
    def add_arguments(self, parser):
        parser.add_argument("job_id")
        parser.add_argument("--worker-stopped", action="store_true")
    def handle(self, *args, **opts):
        if not opts["worker_stopped"]:
            raise CommandError("Stop the worker that owned the job, then confirm --worker-stopped.")
        changed = Job.objects.filter(pk=opts["job_id"], status__in=["running", "failed"]).update(status="queued", error="", progress=0)
        self.stdout.write(f"Requeued {changed} job(s).")
