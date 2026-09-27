import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from tracker.models import Job
from tracker.jobs import run_job

class Command(BaseCommand):
    help = "Run the durable job worker. Use --once to drain queued jobs and exit."
    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
    def handle(self, *args, **options):
        self.stdout.write("StrengthTracker worker ready")
        try:
            while True:
                close_old_connections()
                job_id = Job.objects.filter(status="queued").order_by("created_at").values_list("pk", flat=True).first()
                if job_id:
                    run_job(job_id)
                elif options["once"]:
                    break
                else:
                    time.sleep(1)
        except KeyboardInterrupt:
            self.stdout.write("Worker stopped")
