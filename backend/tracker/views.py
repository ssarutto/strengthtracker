import io
import json
from django.db import transaction, IntegrityError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, viewsets, serializers
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle
from . import models as db, services as svc, jobs
from .serializers import ProfileSerializer, LiftSerializer, WorkoutSerializer, WorkoutInputSerializer, JobSerializer, ForecastSerializer
from .domain import model as dm, importing as imp, exporting as exp
from .errors import Conflict

class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    def get_object(self):
        return self.request.user
    def perform_update(self, serializer):
        # Do not use a stale request.user to write over the concurrent history counter.
        with transaction.atomic():
            user = db.User.objects.select_for_update().get(pk=self.request.user.pk)
            for key, value in serializer.validated_data.items():
                setattr(user, key, value)
            user.save(update_fields=list(serializer.validated_data))
            serializer.instance = user

class LiftViewSet(viewsets.ModelViewSet):
    serializer_class = LiftSerializer
    throttle_scope = "jobs"
    http_method_names = ["get", "post", "patch", "head", "options"]
    def get_queryset(self):
        return db.Lift.objects.filter(user=self.request.user)
    def perform_create(self, serializer):
        with transaction.atomic():
            user = db.User.objects.select_for_update().get(pk=self.request.user.pk)
            name = serializer.validated_data["name"]
            if db.Lift.objects.filter(user=user, normalized_name=name.casefold()).exists():
                raise Conflict("That lift already exists.")
            serializer.save(user=user, normalized_name=name.casefold())
            user.data_version += 1
            user.save(update_fields=["data_version"])
    def perform_update(self, serializer):
        with transaction.atomic():
            user = db.User.objects.select_for_update().get(pk=self.request.user.pk)
            name = serializer.validated_data.get("name", serializer.instance.name)
            if db.Lift.objects.filter(user=user, normalized_name=name.casefold()).exclude(pk=serializer.instance.pk).exists():
                raise Conflict("That lift already exists.")
            serializer.save(normalized_name=name.casefold())
            user.data_version += 1
            user.save(update_fields=["data_version"])
    @action(detail=True, methods=["get", "patch"])
    def config(self, request, pk=None):
        lift = self.get_object()
        if request.method == "GET":
            return Response(svc.configuration(lift))
        with transaction.atomic():
            db.User.objects.select_for_update().get(pk=request.user.pk)
            config, _ = db.ModelConfig.objects.select_for_update().get_or_create(lift=lift)
            if request.data.get("version") != config.version:
                raise Conflict("Model settings changed. Reload them first.")
            params = request.data.get("params", {})
            if not isinstance(params, dict) or set(params) - set(dm.DEFAULT_PARAMS):
                raise ValueError("Unknown model parameter.")
            config.params = dm.checked_params(config.params | params)
            config.calibration = {}  # do not reuse a posterior under changed noise assumptions
            config.version += 1
            config.save()
        return Response(svc.configuration(lift))
    @action(detail=True, methods=["get"])
    def overview(self, request, pk=None):
        lift = self.get_object()
        config = svc.configuration(lift)
        history = svc.workouts(request.user, lift.pk)
        model = dm.StrengthModel(config["params"]).run(history)
        frame = model.results_frame()
        current = None
        if model.state is not None:
            current = model.predict_at(max(dm.utcnow(), model.last_date))
        return Response(svc.clean_json({"lift": LiftSerializer(lift).data, "config": config, "sessions": len(history),
            "history_hash": dm.data_hash(history), "current": current, "gain": model.gain_estimate(),
            "records": frame.tail(300).to_dict("records"), "records_total": len(frame),
            "scores": exp.score_stored_forecasts(svc.Repository(), request.user.pk, lift.pk).to_dict("records"),
            "note": "Model estimates, not measured physiology. Current values are conditional on selected parameters; forecasts can integrate the half-life/dose grid."}))
    @action(detail=True, methods=["post"], throttle_classes=[ScopedRateThrottle], throttle_scope="jobs")
    def analyze(self, request, pk=None):
        self.get_object()
        kind = request.data.get("kind", "forecast")
        options = request.data.get("options", {})
        if not isinstance(options, dict):
            raise ValueError("Options must be an object.")
        payload = jobs.analysis_payload(request.user, pk, kind, options)
        job = jobs.enqueue(request.user, kind, payload, svc.idempotency_key(request))
        job.refresh_from_db()
        return Response(JobSerializer(job).data, status=202)
    @action(detail=True, methods=["post"], url_path="apply-calibration")
    def apply_calibration(self, request, pk=None):
        lift = self.get_object()
        with transaction.atomic():
            db.User.objects.select_for_update().get(pk=request.user.pk)
            job = get_object_or_404(db.Job, pk=request.data.get("job_id"), user=request.user, kind="calibrate", status="succeeded")
            if str(job.payload.get("lift_id")) != str(lift.pk):
                raise ValueError("This calibration belongs to a different lift.")
            config = db.ModelConfig.objects.select_for_update().get(lift=lift)
            if config.calibration.get("job_id") == str(job.pk):
                return Response(svc.configuration(lift))
            jobs.current_analysis(job)
            if not job.result["fit"]["success"]:
                raise ValueError("The optimizer did not converge; do not apply this fit.")
            config.params = job.result["fit"]["params"]
            config.calibration = job.result["calibration"] | {"job_id": str(job.pk)}
            config.version += 1
            config.save()
        return Response(svc.configuration(lift))

class WorkoutViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = WorkoutSerializer
    def get_queryset(self):
        qs = db.Workout.objects.filter(lift__user=self.request.user, deleted_at__isnull=True).select_related("lift").prefetch_related("sets")
        if self.request.query_params.get("lift"):
            qs = qs.filter(lift_id=self.request.query_params["lift"])
        return qs.order_by("-performed_at", "-id")
    def create(self, request):
        payload = WorkoutInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = svc.save_workout(request.user, payload.validated_data, svc.idempotency_key(request))
        return Response(result, status=201)
    def update(self, request, pk=None):
        # Ownership is checked inside the transaction even for replayed keys.
        get_object_or_404(db.Workout, pk=pk, lift__user=request.user)
        payload = WorkoutInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        return Response(svc.save_workout(request.user, payload.validated_data, svc.idempotency_key(request), int(pk)))
    def destroy(self, request, pk=None):
        get_object_or_404(db.Workout, pk=pk, lift__user=request.user)
        version = dm.finite_number(request.data.get("version"), "version", 1, 1e9, True)
        return Response(svc.delete_workout(request.user, int(pk), version, svc.idempotency_key(request)))

class UndoView(APIView):
    def post(self, request, operation_id):
        return Response(svc.undo(request.user, operation_id, svc.idempotency_key(request)))

class JobViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = JobSerializer
    def get_queryset(self):
        return db.Job.objects.filter(user=self.request.user)

class UploadView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    def get(self, request):
        return Response(svc.clean_json(list(db.Upload.objects.filter(user=request.user).order_by("-created_at").values("id", "name", "sheets", "created_at"))))
    def post(self, request):
        uploaded = request.FILES.get("file")
        if not uploaded or uploaded.size > 50 * 1024 * 1024:
            raise ValueError("Choose an Excel or CSV file no larger than 50 MB.")
        if db.Upload.objects.filter(user=request.user).count() >= 30:
            raise ValueError("Delete an older upload before adding another (maximum 30).")
        content = uploaded.read()
        try:
            sheets = imp.upload_sheets(content, uploaded.name)
        except ValueError:
            raise
        except Exception:
            raise ValueError("Unable to read this workbook. Check the format and remove password protection.") from None
        uploaded.seek(0)
        item = db.Upload.objects.create(user=request.user, file=uploaded, name=uploaded.name, sheets=sheets)
        return Response({"id": str(item.pk), "name": item.name, "sheets": sheets}, status=201)

class UploadInspectView(APIView):
    def post(self, request, upload_id):
        upload = get_object_or_404(db.Upload, pk=upload_id, user=request.user)
        sheet = request.data.get("sheet", upload.sheets[0])
        if sheet not in upload.sheets:
            raise ValueError("Unknown sheet.")
        header = request.data.get("header_row")
        if header is not None:
            header = dm.finite_number(header, "header row", 0, 100000, True)
        last = dm.finite_number(request.data.get("last_row", 0), "last row", 0, 100032, True)
        with upload.file.open("rb") as f:
            try:
                frame = imp.read_sheet(f.read(), upload.name, sheet, header, last)
            except ValueError:
                raise
            except Exception:
                raise ValueError("The selected sheet could not be parsed. Check its format and header row.") from None
        return Response(svc.clean_json({"sheet": sheet, "columns": list(frame.columns), "mapping": imp.infer_columns(frame.columns),
            "wide": bool(imp.wide_columns(frame.columns)), "sample": frame.head(8).fillna("").to_dict("records"),
            "header_row": frame.attrs["header_row"], "row_count": len(frame)}))
    def delete(self, request, upload_id):
        upload = get_object_or_404(db.Upload, pk=upload_id, user=request.user)
        from django.db.models import Q
        preview_ids = [str(x) for x in db.ImportPreview.objects.filter(upload=upload).values_list("pk", flat=True)]
        if db.Job.objects.filter(user=request.user, status__in=["queued", "running"]).filter(Q(payload__upload_id=str(upload.pk)) | Q(payload__preview_id__in=preview_ids)).exists():
            raise Conflict("Wait for jobs using this upload to finish.")
        upload.file.delete(save=False)
        upload.delete()
        return Response(status=204)

class PreviewView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "jobs"
    def post(self, request):
        upload = get_object_or_404(db.Upload, pk=request.data.get("upload_id"), user=request.user)
        sheets = request.data.get("sheets")
        if not isinstance(sheets, list) or not all(isinstance(c, dict) and isinstance(c.get("sheet"), str) for c in sheets):
            raise ValueError("Provide a list of sheet configurations.")
        job = jobs.enqueue(request.user, "import_preview", {"upload_id": str(upload.pk), "sheets": sheets}, svc.idempotency_key(request))
        job.refresh_from_db()
        return Response(JobSerializer(job).data, status=202)

class CommitView(APIView):
    def post(self, request, preview_id):
        get_object_or_404(db.ImportPreview, pk=preview_id, user=request.user)
        policy = request.data.get("policy", "skip")
        if policy not in ("skip", "merge", "replace"):
            raise ValueError("Choose skip, merge or replace.")
        job = jobs.enqueue(request.user, "import_commit", {"preview_id": str(preview_id), "policy": policy}, svc.idempotency_key(request))
        job.refresh_from_db()
        return Response(JobSerializer(job).data, status=202)

class PreviewErrorsView(APIView):
    def get(self, request, preview_id):
        preview = get_object_or_404(db.ImportPreview, pk=preview_id, user=request.user)
        response = HttpResponse(json.dumps(preview.errors, indent=2), content_type="application/json")
        response["Content-Disposition"] = 'attachment; filename="import_errors.json"'
        return response

class ForecastViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ForecastSerializer
    def get_queryset(self):
        qs = db.Forecast.objects.filter(lift__user=self.request.user)
        if self.request.query_params.get("lift"):
            qs = qs.filter(lift_id=self.request.query_params["lift"])
        return qs
    def create(self, request):
        with transaction.atomic():
            db.User.objects.select_for_update().get(pk=request.user.pk)
            job = get_object_or_404(db.Job, pk=request.data.get("job_id"), user=request.user, kind="forecast", status="succeeded")
            previous = db.Forecast.objects.filter(job=job).first()
            if previous:
                return Response(ForecastSerializer(previous).data)
            lift, history = jobs.current_analysis(job)
            target = dm.stamp(job.result["prediction"]["when"])
            if target <= dm.utcnow():
                raise Conflict("The target time passed; issue a new forecast for a future session.")
            result = db.Forecast.objects.create(lift=lift, job=job, target_at=target.to_pydatetime(), snapshot=job.result)
        return Response(ForecastSerializer(result).data, status=201)

class ExportView(APIView):
    def get(self, request, kind):
        repo = svc.Repository()
        if kind == "xlsx":
            content, mime = exp.excel_export(repo, request.user.pk), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif kind == "json":
            content, mime = exp.backup_json(repo, request.user.pk), "application/json"
        elif kind == "csv":
            frame = exp.raw_frame(svc.workouts(request.user), request.user.display_unit)
            for col in ["lift", "session_tag", "notes"]:
                frame[col] = frame[col].map(lambda v: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v)
            content, mime = frame.to_csv(index=False).encode("utf-8-sig"), "text/csv"
        else:
            raise ValueError("Choose xlsx, csv, or json.")
        response = HttpResponse(content, content_type=mime)
        response["Content-Disposition"] = f'attachment; filename="strengthtracker.{kind}"'
        response["Cache-Control"] = "no-store"
        return response

def health(request):
    from django.http import JsonResponse
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok", "version": dm.APP_VERSION})
