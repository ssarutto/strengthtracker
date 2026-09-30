import copy
import hashlib
import io
import json
import tempfile
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from rest_framework.test import APIClient
from tracker import models as db, services as svc, jobs
from tracker.domain import model as dm

class ApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = db.User.objects.create_user(username="alice", password="strong-test-password-918")
        cls.other = db.User.objects.create_user(username="bob", password="another-good-password-54")
        cls.lift = db.Lift.objects.create(user=cls.user, name="Bench", normalized_name="bench")
        cls.other_lift = db.Lift.objects.create(user=cls.other, name="Bench", normalized_name="bench")
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.tmp = tempfile.TemporaryDirectory()
        self.setting = override_settings(MEDIA_ROOT=self.tmp.name)
        self.setting.enable()
        self.addCleanup(self.setting.disable)
        self.addCleanup(self.tmp.cleanup)
    def post(self, path, payload, key=None, method="post"):
        return getattr(self.client, method)("/api/v1" + path, payload, format="json", HTTP_IDEMPOTENCY_KEY=key or str(uuid.uuid4()))
    def payload(self, **kwargs):
        return dict(lift_id=self.lift.pk, performed_at="2025-03-05T18:00:00Z", session_tag="daily", notes="test", unit="lb",
            sets=[{"weight": 200, "reps": 5, "rir": 2, "set_type": "work", "include_in_estimate": True}]) | kwargs
    def save(self, **kwargs):
        response = self.post("/workouts/", self.payload(**kwargs))
        self.assertEqual(response.status_code, 201, response.data)
        return response.data
    def make_history(self, n=12):
        history, _ = dm.simulate_lifter(sessions=n)
        for w in history:
            w.lift = self.lift.name
            svc.write_workout(self.lift, w)
        return history
    def finish_job(self, response):
        self.assertEqual(response.status_code, 202, response.data)
        jobs.run_job(response.data["id"])
        job = db.Job.objects.get(pk=response.data["id"])
        self.assertEqual(job.status, "succeeded", job.error)
        return job
    def preview(self, csv):
        upload = self.client.post("/api/v1/uploads/", {"file": SimpleUploadedFile("sessions.csv", csv.encode(), content_type="text/csv")}, format="multipart")
        self.assertEqual(upload.status_code, 201, upload.data)
        inspect = self.post(f"/uploads/{upload.data['id']}/inspect/", {"sheet": "csv"})
        self.assertEqual(inspect.status_code, 200, inspect.data)
        job = self.finish_job(self.post("/imports/preview/", {"upload_id": upload.data["id"], "sheets": [{"sheet": "csv", "mapping": inspect.data["mapping"], "unit": "lb", "tz": "UTC"}]}))
        return job.result, upload.data

    def test_auth_required_and_owner_scoping(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/v1/lifts/").status_code, 401)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(f"/api/v1/lifts/{self.other_lift.pk}/overview/").status_code, 404)
        self.assertEqual(self.post("/workouts/", self.payload(lift_id=self.other_lift.pk)).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/lifts/").data["count"], 1)

    def test_workout_save_edit_delete_undo_and_versions(self):
        saved = self.save()
        row = self.client.get(f"/api/v1/workouts/{saved['workout_id']}/").data
        self.assertEqual(row["sets"][0]["rir"], 2)
        change = self.payload(notes="changed", version=1)
        result = self.post(f"/workouts/{row['id']}/", change, method="put")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(self.post(f"/workouts/{row['id']}/", change, method="put").status_code, 409)
        deleted = self.post(f"/workouts/{row['id']}/", {"version": 2}, method="delete")
        self.assertEqual(deleted.status_code, 200, deleted.data)
        self.assertEqual(self.client.get(f"/api/v1/workouts/{row['id']}/").status_code, 404)
        restored = self.post(f"/operations/{deleted.data['operation_id']}/undo/", {})
        self.assertEqual(restored.status_code, 200, restored.data)
        self.assertEqual(self.client.get(f"/api/v1/workouts/{row['id']}/").data["notes"], "changed")

    def test_duplicate_key_replay_and_payload_conflict(self):
        key = str(uuid.uuid4())
        first = self.post("/workouts/", self.payload(), key)
        second = self.post("/workouts/", self.payload(), key)
        self.assertEqual(first.data, second.data)
        self.assertEqual(db.Workout.objects.count(), 1)
        self.assertEqual(self.post("/workouts/", self.payload(notes="different"), key).status_code, 409)
        self.assertEqual(self.post("/workouts/", self.payload()).status_code, 409)
        self.assertEqual(self.client.post("/api/v1/workouts/", self.payload(), format="json").status_code, 400)

    def test_unit_conversion_unknown_rir_and_validation(self):
        saved = self.save(unit="kg", sets=[{"weight": 100, "reps": 5, "rir": None}])
        row = db.WorkoutSet.objects.get(workout_id=saved["workout_id"])
        self.assertAlmostEqual(row.weight, 100 * dm.LB_PER_KG)
        self.assertIsNone(row.rir)
        for data in [self.payload(sets=[]), self.payload(sets=[{"weight": 100, "reps": 5.5}]), self.payload(performed_at="2100-01-01"), self.payload(sets=[{"weight": -1, "reps": 5}])]:
            self.assertEqual(self.post("/workouts/", data).status_code, 400)

    def test_manual_dst_ambiguity_rejected(self):
        self.user.timezone = "America/New_York"
        self.user.save()
        self.assertEqual(self.post("/workouts/", self.payload(performed_at="2025-11-02T01:30:00")).status_code, 400)

    def test_date_only_workouts_use_local_midnight_and_keep_existing_time(self):
        self.user.timezone = "America/New_York"
        self.user.save()
        created = self.save(performed_at="2025-03-05")
        row = db.Workout.objects.get(pk=created["workout_id"])
        self.assertEqual(row.performed_at.isoformat(), "2025-03-05T05:00:00+00:00")
        self.assertEqual(str(row.local_date), "2025-03-05")

        timed = self.save(performed_at="2025-03-05T18:00:00Z", session_tag="evening")
        changed = self.post(f"/workouts/{timed['workout_id']}/", self.payload(
            performed_at="2025-03-05", session_tag="evening", notes="edited", version=1), method="put")
        self.assertEqual(changed.status_code, 200, changed.data)
        row = db.Workout.objects.get(pk=timed["workout_id"])
        self.assertEqual(row.performed_at.isoformat(), "2025-03-05T18:00:00+00:00")
        moved = self.post(f"/workouts/{timed['workout_id']}/", self.payload(
            performed_at="2025-03-06", session_tag="evening", notes="edited", version=2), method="put")
        self.assertEqual(moved.status_code, 200, moved.data)
        row.refresh_from_db()
        self.assertEqual(row.performed_at.isoformat(), "2025-03-06T05:00:00+00:00")
        self.assertEqual(str(row.local_date), "2025-03-06")

    def test_date_only_rejects_skipped_and_ambiguous_midnight(self):
        self.user.timezone = "America/Havana"
        self.user.save()
        for selected in ("2025-03-09", "2025-11-02"):
            response = self.post("/workouts/", self.payload(performed_at=selected))
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn("Local midnight", str(response.data))
        self.assertEqual(db.Workout.objects.count(), 0)

    def test_child_resources_cannot_cross_accounts(self):
        saved = self.save()
        preview, upload = self.preview("date,lift,weight,reps,rir\n2025-01-01,Bench,200,5,2\n")
        job = db.Job.objects.filter(user=self.user).first()
        self.client.force_authenticate(self.other)
        for path in [f"/workouts/{saved['workout_id']}/", f"/jobs/{job.pk}/", f"/imports/{preview['preview_id']}/errors/"]:
            self.assertEqual(self.client.get("/api/v1" + path).status_code, 404)
        for path, body in [(f"/uploads/{upload['id']}/inspect/", {"sheet": "csv"}), (f"/imports/{preview['preview_id']}/commit/", {"policy": "replace"}), (f"/operations/{saved['operation_id']}/undo/", {})]:
            self.assertEqual(self.post(path, body).status_code, 404)
        self.assertEqual(self.post(f"/workouts/{saved['workout_id']}/", self.payload(version=1), method="put").status_code, 404)

    def test_import_chronological_atomic_duplicate_and_undo(self):
        csv = "date,lift,weight kg,reps,rir,sets\n2025-03-05,Bench,100,5,2,3\n2025-01-01,Squat,150,4,1,2\n"
        preview, _ = self.preview(csv)
        self.assertEqual(preview["summary"]["sets"], 5)
        self.assertEqual(preview["sessions"][0]["lift"], "Squat")
        job = self.finish_job(self.post(f"/imports/{preview['preview_id']}/commit/", {"policy": "skip"}))
        self.assertEqual(job.result["created"], 2)
        self.assertEqual(db.WorkoutSet.objects.count(), 5)
        self.assertAlmostEqual(db.WorkoutSet.objects.filter(workout__lift=self.lift).first().weight, 100 * dm.LB_PER_KG)
        second, _ = self.preview(csv)
        result = self.finish_job(self.post(f"/imports/{second['preview_id']}/commit/", {"policy": "merge"}))
        self.assertEqual(result.result["skipped"], 2)
        self.assertEqual(db.WorkoutSet.objects.count(), 5)
        self.assertEqual(self.post(f"/operations/{job.result['operation_id']}/undo/", {}).status_code, 200)
        self.assertEqual(db.Workout.objects.filter(deleted_at__isnull=True).count(), 0)

    def test_import_row_errors_block_commit_and_stale_preview(self):
        preview, _ = self.preview("date,lift,weight,reps,rir\n2025-01-01,Bench,200,5,2\n2025-01-02,Bench,bad,5,2\n")
        self.assertGreater(preview["summary"]["errors"], 0)
        response = self.post(f"/imports/{preview['preview_id']}/commit/", {"policy": "skip"})
        jobs.run_job(response.data["id"])
        self.assertEqual(db.Job.objects.get(pk=response.data["id"]).status, "failed")
        self.assertEqual(db.Workout.objects.count(), 0)
        preview, _ = self.preview("date,lift,weight,reps,rir\n2025-01-01,Bench,200,5,2\n")
        self.save()
        with self.assertRaises(svc.Conflict): svc.commit_import(self.user, preview["preview_id"], "skip", "stale-key")

    def test_import_merge_replace_receipts_and_undo(self):
        self.save()
        csv = "date,lift,weight,reps,rir\n2025-03-05T18:00:00Z,Bench,210,5,2\n"
        preview, _ = self.preview(csv)
        merged = svc.commit_import(self.user, preview["preview_id"], "merge", "merge-key")
        self.assertEqual(db.WorkoutSet.objects.count(), 2)
        preview2, _ = self.preview(csv.replace(",210,", ",220,"))
        replaced = svc.commit_import(self.user, preview2["preview_id"], "replace", "replace-key")
        self.assertEqual(db.WorkoutSet.objects.count(), 1)
        svc.undo(self.user, replaced["operation_id"], "undo-replace-key")
        self.assertEqual(db.WorkoutSet.objects.count(), 2)
        preview3, _ = self.preview(csv)
        again = svc.commit_import(self.user, preview3["preview_id"], "merge", "repeat-merge-key")
        self.assertEqual(again["skipped"], 1)

    def test_import_rolls_back_on_mid_batch_failure(self):
        preview, _ = self.preview("date,lift,weight,reps,rir\n2025-01-01,Bench,200,5,2\n2025-01-02,Squat,300,5,2\n")
        original = svc.write_workout
        count = 0
        def broken(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 2: raise ValueError("injected failure")
            return original(*args, **kwargs)
        with patch.object(svc, "write_workout", side_effect=broken), self.assertRaises(ValueError):
            svc.commit_import(self.user, preview["preview_id"], "skip", "rollback-key")
        self.assertEqual(db.Workout.objects.count(), 0)
        self.assertEqual(db.Operation.objects.count(), 0)

    def test_undo_rejects_later_edits(self):
        saved = self.save()
        self.post(f"/workouts/{saved['workout_id']}/", self.payload(notes="later", version=1), method="put")
        self.assertEqual(self.post(f"/operations/{saved['operation_id']}/undo/", {}).status_code, 409)

    def test_forecast_is_server_generated_immutable_and_owner_scoped(self):
        self.make_history()
        target = (timezone.now() + timedelta(days=3)).isoformat()
        job = self.finish_job(self.post(f"/lifts/{self.lift.pk}/analyze/", {"kind": "forecast", "options": {"target": target, "reps": 5, "rir": 2, "count": 3}}))
        plan = job.result["prediction"]["prescription"]
        self.assertEqual((plan["sets"], plan["reps"], plan["rir"]), (3, 5, 2))
        self.assertAlmostEqual(plan["weight_lb"], job.result["prediction"]["mean"] * 30 / 36)
        response = self.post("/forecasts/", {"job_id": str(job.pk), "prediction": {"mean": -999}})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotEqual(response.data["snapshot"]["prediction"]["mean"], -999)
        self.assertEqual(response.data["snapshot"]["prediction"]["prescription"], plan)
        self.assertEqual(self.post("/forecasts/", {"job_id": str(job.pk)}).status_code, 200)
        self.assertEqual(db.Forecast.objects.count(), 1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/api/v1/forecasts/{response.data['id']}/").status_code, 404)
        self.assertEqual(self.post("/forecasts/", {"job_id": str(job.pk)}).status_code, 404)

    def test_stale_forecast_and_config_guard(self):
        self.make_history()
        target = (timezone.now() + timedelta(days=3)).isoformat()
        job = self.finish_job(self.post(f"/lifts/{self.lift.pk}/analyze/", {"kind": "forecast", "options": {"target": target}}))
        self.save()
        self.assertEqual(self.post("/forecasts/", {"job_id": str(job.pk)}).status_code, 409)
        config = self.client.get(f"/api/v1/lifts/{self.lift.pk}/config/").data
        changed = self.post(f"/lifts/{self.lift.pk}/config/", {"version": config["version"], "params": {"half_life_days": 3}}, method="patch")
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(self.post(f"/lifts/{self.lift.pk}/config/", {"version": config["version"], "params": {}}, method="patch").status_code, 409)
        self.assertEqual(self.post(f"/lifts/{self.lift.pk}/config/", {"version": 2, "params": {"invented": 3}}, method="patch").status_code, 400)

    def test_calibration_apply_profile_and_prefix_backtest(self):
        self.make_history(12)
        job = self.finish_job(self.post(f"/lifts/{self.lift.pk}/analyze/", {"kind": "calibrate", "options": {"points": 7}}))
        response = self.post(f"/lifts/{self.lift.pk}/apply-calibration/", {"job_id": str(job.pk)})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["calibration"]["grid"]), 49)
        self.assertEqual(self.post(f"/lifts/{self.lift.pk}/apply-calibration/", {"job_id": str(job.pk)}).status_code, 200)
        test = self.finish_job(self.post(f"/lifts/{self.lift.pk}/analyze/", {"kind": "backtest", "options": {"holdout": 3, "tune": True}}))
        self.assertEqual(len(test.result["summary"]), 3)

    def test_job_claim_and_idempotency(self):
        self.make_history()
        payload = jobs.analysis_payload(self.user, self.lift.pk, "projection", {})
        first = jobs.enqueue(self.user, "projection", payload, "same-job-key")
        self.assertEqual(first.pk, jobs.enqueue(self.user, "projection", payload, "same-job-key").pk)
        self.assertTrue(jobs.run_job(first.pk))
        self.assertFalse(jobs.run_job(first.pk))

    def test_exports_and_profile_privacy(self):
        for kind in ("json", "csv", "xlsx"):
            response = self.client.get(f"/api/v1/exports/{kind}/")
            self.assertEqual(response.status_code, 200)
            self.assertGreater(len(response.content), 0)
        self.save(notes="=HYPERLINK(\"bad\")")
        import openpyxl
        response = self.client.get("/api/v1/exports/xlsx/")
        book = openpyxl.load_workbook(io.BytesIO(response.content))
        self.assertTrue(all(c.data_type != "f" for sheet in book for row in sheet for c in row))
        archive = json.loads(self.client.get("/api/v1/exports/json/").content)
        self.assertNotIn("password", archive["profile"])
        self.assertNotIn("recovery_digest", archive["profile"])
        self.assertEqual(self.post("/me/", {"timezone": "not/a/zone"}, method="patch").status_code, 400)

    def test_multisheet_excel_upload_preview_commit(self):
        import openpyxl
        book = openpyxl.Workbook()
        for index, name in enumerate(["later", "earlier"]):
            sheet = book.active if index == 0 else book.create_sheet()
            sheet.title = name
            sheet.append(["training export"])
            sheet.append(["Date", "Exercise", "Load (kg)", "Reps", "RPE", "Sets"])
            sheet.append(["2025-03-05" if index == 0 else "2025-01-01", "Bench", 100, 5, 8, 3])
        output = io.BytesIO(); book.save(output)
        upload = self.client.post("/api/v1/uploads/", {"file": SimpleUploadedFile("workbook.xlsx", output.getvalue())}, format="multipart")
        self.assertEqual(upload.status_code, 201, upload.data)
        configs = []
        for name in upload.data["sheets"]:
            result = self.post(f"/uploads/{upload.data['id']}/inspect/", {"sheet": name})
            self.assertEqual(result.data["header_row"], 1)
            configs.append({"sheet": name, "header_row": 1, "mapping": result.data["mapping"], "unit": "lb"})
        job = self.finish_job(self.post("/imports/preview/", {"upload_id": upload.data["id"], "sheets": configs}))
        self.assertEqual(job.result["summary"]["sets"], 6)
        self.assertIn("2025-01-01", job.result["sessions"][0]["when"])
        self.finish_job(self.post(f"/imports/{job.result['preview_id']}/commit/", {"policy": "skip"}))
        self.assertEqual(db.WorkoutSet.objects.count(), 6)
        self.assertAlmostEqual(db.WorkoutSet.objects.first().weight, 100 * dm.LB_PER_KG)

    def test_pending_commit_protects_upload_and_cleanup_keeps_workouts(self):
        preview, upload = self.preview("date,lift,weight,reps,rir\n2025-01-01,Bench,200,5,2\n")
        commit = self.post(f"/imports/{preview['preview_id']}/commit/", {"policy": "skip"})
        self.assertEqual(self.post(f"/uploads/{upload['id']}/inspect/", {}, method="delete").status_code, 409)
        jobs.run_job(commit.data["id"])
        self.assertEqual(self.post(f"/uploads/{upload['id']}/inspect/", {}, method="delete").status_code, 204)
        self.assertEqual(db.WorkoutSet.objects.count(), 1)

class AuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
    def post(self, path, data):
        return self.client.post("/api/v1/auth/" + path + "/", data, format="json")
    def register(self):
        result = self.post("register", {"username": "newuser", "password": "correct-horse-tracker-438"})
        self.assertEqual(result.status_code, 201, result.data)
        return result.data
    def test_browser_preflight_allows_idempotent_posts(self):
        response = self.client.options(
            "/api/v1/lifts/1/analyze/",
            HTTP_ORIGIN="http://localhost:19006",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type,idempotency-key",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Access-Control-Allow-Origin"], "http://localhost:19006")
        self.assertIn("idempotency-key", response["Access-Control-Allow-Headers"].lower())
    def test_register_login_refresh_logout_and_old_refresh_rejected(self):
        data = self.register()
        refresh = self.post("refresh", {"refresh": data["refresh"]})
        self.assertEqual(refresh.status_code, 200)
        self.assertNotEqual(refresh.data["refresh"], data["refresh"])
        self.assertEqual(self.post("refresh", {"refresh": data["refresh"]}).status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + refresh.data["access"])
        self.assertEqual(self.client.get("/api/v1/me/").status_code, 200)
        self.assertEqual(self.post("logout", {"refresh": refresh.data["refresh"]}).status_code, 204)
        self.assertEqual(self.post("refresh", {"refresh": refresh.data["refresh"]}).status_code, 401)
    @override_settings(REGISTRATION_OPEN=False)
    def test_closed_registration_keeps_login_available(self):
        db.User.objects.create_user(username="alice", password="strong-test-password-918")
        blocked = self.post("register", {"username": "newuser", "password": "correct-horse-tracker-438"})
        self.assertEqual(blocked.status_code, 403)
        self.assertIn("Registration is closed", blocked.data["detail"])
        self.assertFalse(db.User.objects.filter(username="newuser").exists())
        self.assertEqual(self.post("login", {"username": "alice", "password": "strong-test-password-918"}).status_code, 200)
    def test_recovery_revokes_access_and_refresh_and_rotates_key(self):
        data = self.register()
        result = self.post("recover", {"username": "newuser", "password": "new-secure-password-937", "recovery_key": data["recovery_key"]})
        self.assertEqual(result.status_code, 200, result.data)
        self.assertNotEqual(data["recovery_key"], result.data["recovery_key"])
        self.assertEqual(self.post("refresh", {"refresh": data["refresh"]}).status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + data["access"])
        self.assertEqual(self.client.get("/api/v1/me/").status_code, 401)
    def test_lockout_and_password_validation(self):
        self.assertEqual(self.post("register", {"username": "x", "password": "password"}).status_code, 400)
        self.register()
        for _ in range(5):
            self.assertEqual(self.post("login", {"username": "newuser", "password": "wrong"}).status_code, 401)
        self.assertEqual(self.post("login", {"username": "newuser", "password": "correct-horse-tracker-438"}).status_code, 401)
        db.User.objects.filter(username="newuser").update(locked_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post("login", {"username": "newuser", "password": "correct-horse-tracker-438"}).status_code, 200)

class WebHostingTests(TestCase):
    def test_web_entry_is_separate_from_api_and_private_files(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "index.html").write_text("<html>StrengthTracker web</html>")
            with override_settings(WEB_DIST=Path(directory)):
                page = self.client.get("/")
                self.assertEqual(page.status_code, 200)
                self.assertIn(b"StrengthTracker web", page.content)
                self.assertEqual(page["Cache-Control"], "no-store")
                self.assertEqual(self.client.get("/health/").status_code, 200)
                self.assertEqual(self.client.get("/api/v1/lifts/").status_code, 401)
                self.assertEqual(self.client.get("/private_media/secret.xlsx").status_code, 404)
