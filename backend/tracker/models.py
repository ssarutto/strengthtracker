import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from .domain.model import DEFAULT_PARAMS

def default_params():
    return dict(DEFAULT_PARAMS)

def private_upload(instance, filename):
    return f"uploads/{instance.user_id}/{instance.id}.{filename.rsplit('.', 1)[-1].lower()}"

class User(AbstractUser):
    display_unit = models.CharField(max_length=2, default="lb")
    timezone = models.CharField(max_length=80, default="UTC")
    pool_opt_in = models.BooleanField(default=False)
    data_version = models.PositiveBigIntegerField(default=0)
    recovery_digest = models.CharField(max_length=64, blank=True)
    failed_logins = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

class Lift(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=160)
    normalized_name = models.CharField(max_length=200)
    pool_group = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "normalized_name"], name="unique_user_lift")]
        ordering = ["name", "id"]

class Workout(models.Model):
    lift = models.ForeignKey(Lift, on_delete=models.PROTECT, related_name="workouts")
    performed_at = models.DateTimeField(db_index=True)
    local_date = models.DateField()
    session_tag = models.CharField(max_length=160, default="daily")
    notes = models.TextField(blank=True)
    source = models.CharField(max_length=80, default="manual")
    version = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["performed_at", "id"]
        constraints = [models.UniqueConstraint(fields=["lift", "performed_at", "session_tag"],
            condition=Q(deleted_at__isnull=True), name="unique_active_lift_session")]

class WorkoutSet(models.Model):
    workout = models.ForeignKey(Workout, related_name="sets", on_delete=models.CASCADE)
    set_number = models.PositiveIntegerField()
    weight = models.FloatField()
    reps = models.PositiveIntegerField()
    rir = models.FloatField(null=True, blank=True)
    set_type = models.CharField(max_length=8, default="work")
    include_in_estimate = models.BooleanField(default=True)
    class Meta:
        ordering = ["set_number"]
        constraints = [models.UniqueConstraint(fields=["workout", "set_number"], name="unique_set_number"),
            models.CheckConstraint(condition=Q(weight__gte=0, weight__lte=10000), name="valid_weight"),
            models.CheckConstraint(condition=Q(reps__gte=1, reps__lte=100), name="valid_reps"),
            models.CheckConstraint(condition=Q(rir__isnull=True) | Q(rir__gte=0, rir__lte=10), name="valid_rir"),
            models.CheckConstraint(condition=Q(set_type__in=["work", "warmup"]), name="valid_set_type")]

class ModelConfig(models.Model):
    lift = models.OneToOneField(Lift, on_delete=models.CASCADE, related_name="configuration")
    params = models.JSONField(default=default_params)
    calibration = models.JSONField(default=dict)
    legacy_params = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)

class Operation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    kind = models.CharField(max_length=24)
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    undone = models.BooleanField(default=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_operation_key")]

class Revision(models.Model):
    operation = models.ForeignKey(Operation, related_name="revisions", on_delete=models.CASCADE)
    workout = models.ForeignKey(Workout, on_delete=models.PROTECT)
    before = models.JSONField(null=True)
    after_version = models.PositiveIntegerField()
    receipts_before = models.JSONField(default=list)

class ImportReceipt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    fingerprint = models.CharField(max_length=64)
    workout = models.ForeignKey(Workout, on_delete=models.CASCADE)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "fingerprint"], name="unique_import_receipt")]

class Upload(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    file = models.FileField(upload_to=private_upload)
    name = models.CharField(max_length=255)
    sheets = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

class ImportPreview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    upload = models.ForeignKey(Upload, on_delete=models.CASCADE)
    workouts = models.JSONField(default=list)
    errors = models.JSONField(default=list)
    warnings = models.JSONField(default=list)
    summary = models.JSONField(default=dict)
    data_version = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

class Job(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    key = models.CharField(max_length=100)
    kind = models.CharField(max_length=24)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=12, default="queued", db_index=True)
    progress = models.FloatField(default=0)
    result = models.JSONField(default=dict)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    heartbeat_at = models.DateTimeField(null=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_job_key")]
        ordering = ["-created_at"]

class Forecast(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lift = models.ForeignKey(Lift, on_delete=models.PROTECT)
    job = models.OneToOneField(Job, null=True, on_delete=models.SET_NULL)
    issued_at = models.DateTimeField(auto_now_add=True)
    target_at = models.DateTimeField()
    snapshot = models.JSONField()
    class Meta:
        ordering = ["-issued_at"]

class LegacyImport(models.Model):
    """Idempotent source/account mapping for the explicit read-only migration."""
    source_hash = models.CharField(max_length=64)
    legacy_user_id = models.BigIntegerField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    metadata = models.JSONField(default=dict)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["source_hash", "legacy_user_id"], name="unique_legacy_import")]
