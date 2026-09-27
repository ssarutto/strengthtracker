"""OpenAPI request/response annotations kept out of domain and persistence code."""
from drf_spectacular.utils import extend_schema, inline_serializer, OpenApiTypes, OpenApiParameter
from rest_framework import serializers as s
from . import views, auth, models
from .serializers import WorkoutInputSerializer, WorkoutSerializer, JobSerializer, ForecastSerializer

def shape(component_name, **fields):
    return inline_serializer(name=component_name, fields=fields)
EMPTY = shape("EmptyRequest")
OBJECT = OpenApiTypes.OBJECT
JOB_ID = shape("JobReference", job_id=s.UUIDField())
VERSION = shape("VersionRequest", version=s.IntegerField(min_value=1))
KEY = OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, OpenApiParameter.HEADER, required=True,
    description="8–100 characters. Reuse for an unchanged retry; use a new key after changing the payload.")
CONFIG = shape("ModelConfiguration", version=s.IntegerField(), params=s.JSONField(), calibration=s.JSONField(required=False), legacy_params=s.JSONField(required=False), model_version=s.CharField(read_only=True))
ANALYSIS = shape("AnalysisRequest", kind=s.ChoiceField(choices=["forecast", "calibrate", "profile", "backtest", "simulation", "projection"]), options=s.JSONField(default=dict))
UPLOAD = shape("UploadResponse", id=s.UUIDField(read_only=True), name=s.CharField(read_only=True), sheets=s.ListField(child=s.CharField(), read_only=True))
SHEET = shape("SheetInspectionRequest", sheet=s.CharField(), header_row=s.IntegerField(required=False, allow_null=True, min_value=0), last_row=s.IntegerField(required=False, min_value=0))
PREVIEW = shape("ImportPreviewRequest", upload_id=s.UUIDField(), sheets=s.ListField(child=s.JSONField()))
POLICY = shape("ImportPolicy", policy=s.ChoiceField(choices=["skip", "merge", "replace"], default="skip"))

def annotate(cls, method, **kwargs):
    setattr(cls, method, extend_schema(**kwargs)(getattr(cls, method)))

for cls, model in [(views.LiftViewSet, models.Lift), (views.WorkoutViewSet, models.Workout), (views.JobViewSet, models.Job), (views.ForecastViewSet, models.Forecast)]:
    cls.queryset = model.objects.none()
annotate(auth.AuthView, "post", request=shape("AuthenticationRequest", username=s.CharField(), password=s.CharField(write_only=True), recovery_key=s.CharField(required=False, write_only=True)), responses=OBJECT)
annotate(auth.LogoutView, "post", request=shape("LogoutRequest", refresh=s.CharField()), responses={204: None})
annotate(auth.RecoveryKeyView, "post", request=shape("RecoveryKeyRequest", password=s.CharField(write_only=True)), responses=OBJECT)
annotate(views.LiftViewSet, "config", request=CONFIG, responses=CONFIG)
annotate(views.LiftViewSet, "overview", responses=OBJECT)
annotate(views.LiftViewSet, "analyze", parameters=[KEY], request=ANALYSIS, responses={202: JobSerializer})
annotate(views.LiftViewSet, "apply_calibration", request=JOB_ID, responses=CONFIG)
annotate(views.WorkoutViewSet, "create", parameters=[KEY], request=WorkoutInputSerializer, responses={201: OBJECT})
annotate(views.WorkoutViewSet, "update", parameters=[KEY], request=WorkoutInputSerializer, responses=OBJECT)
annotate(views.WorkoutViewSet, "destroy", parameters=[KEY], request=VERSION, responses=OBJECT)
annotate(views.UndoView, "post", parameters=[KEY], request=EMPTY, responses=OBJECT)
annotate(views.UploadView, "post", request=shape("FileUpload", file=s.FileField()), responses={201: UPLOAD})
annotate(views.UploadView, "get", responses=UPLOAD.__class__(many=True))
annotate(views.UploadInspectView, "post", request=SHEET, responses=OBJECT)
annotate(views.UploadInspectView, "delete", request=None, responses={204: None})
annotate(views.PreviewView, "post", parameters=[KEY], request=PREVIEW, responses={202: JobSerializer})
annotate(views.CommitView, "post", parameters=[KEY], request=POLICY, responses={202: JobSerializer})
annotate(views.PreviewErrorsView, "get", responses={(200, "application/json"): OpenApiTypes.OBJECT})
annotate(views.ForecastViewSet, "create", request=JOB_ID, responses={201: ForecastSerializer, 200: ForecastSerializer})
annotate(views.ExportView, "get", responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    parameters=[OpenApiParameter("kind", OpenApiTypes.STR, OpenApiParameter.PATH, enum=["xlsx", "csv", "json"])])
