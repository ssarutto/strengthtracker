import base64
import hashlib
import io
import json
import sqlite3
import tempfile
from pathlib import Path
from django.core.management import call_command, CommandError
from django.test import TestCase
from tracker import models as db
from tracker.domain.model import MODEL_VERSION

class LegacyMigrationTests(TestCase):
    def fixture(self, modern=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "legacy.db"
        conn = sqlite3.connect(path)
        conn.executescript('''
        CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, salt TEXT);
        CREATE TABLE lifts(id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT);
        CREATE TABLE workouts(id INTEGER PRIMARY KEY, user_id INTEGER, lift_id INTEGER, date TEXT, notes TEXT);
        CREATE TABLE sets(id INTEGER PRIMARY KEY, user_id INTEGER, workout_id INTEGER, set_number INTEGER, weight REAL, reps INTEGER, rir INTEGER);
        CREATE TABLE model_params(user_id INTEGER, lift_id INTEGER, params TEXT);
        ''')
        password = "migrated-secure-password-842"
        hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), b"legacy-salt", 100000).hex()
        conn.execute("INSERT INTO users VALUES (1, 'legacyuser', ?, 'legacy-salt')", (hashed,))
        conn.execute("INSERT INTO lifts VALUES (1, 1, 'Bench')")
        conn.execute("INSERT INTO workouts VALUES (1, 1, 1, '2025-01-01', 'legacy notes')")
        conn.execute("INSERT INTO sets VALUES (1, 1, 1, 1, 200, 5, 2)")
        if modern:
            conn.executescript('''ALTER TABLE users ADD COLUMN password_iterations INTEGER DEFAULT 100000;
            ALTER TABLE users ADD COLUMN recovery_hash TEXT DEFAULT '';
            ALTER TABLE users ADD COLUMN pool_opt_in INTEGER DEFAULT 1;
            ALTER TABLE workouts ADD COLUMN performed_at TEXT;
            ALTER TABLE workouts ADD COLUMN session_tag TEXT DEFAULT 'daily';
            ALTER TABLE workouts ADD COLUMN deleted INTEGER DEFAULT 0;
            ALTER TABLE sets ADD COLUMN rir_value REAL;
            ALTER TABLE sets ADD COLUMN rir_known INTEGER DEFAULT 0;
            ALTER TABLE sets ADD COLUMN set_type TEXT DEFAULT 'work';
            ALTER TABLE sets ADD COLUMN include_in_estimate INTEGER DEFAULT 1;
            ''')
            conn.execute("UPDATE workouts SET performed_at='2025-01-01T19:30:00+00:00'")
            conn.execute("UPDATE users SET recovery_hash=?", (hashlib.sha256(b"existing-recovery-key").hexdigest(),))
        config = {"model_version": MODEL_VERSION, "params": {"half_life_days": 3.2}} if modern else {"rho": .8, "strength_ceiling": 500}
        conn.execute("INSERT INTO model_params VALUES (1, 1, ?)", (json.dumps(config),))
        conn.commit()
        conn.close()
        return path, password
    def test_dry_run_source_unchanged_idempotent_copy_and_hash_upgrade(self):
        path, password = self.fixture()
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        call_command("migrate_legacy", str(path), stdout=io.StringIO())
        self.assertFalse(db.User.objects.exists())
        call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        user = db.User.objects.get(username="legacyuser")
        self.assertTrue(user.check_password(password))
        user.refresh_from_db()
        self.assertNotIn("$100000$", user.password)
        self.assertEqual(db.WorkoutSet.objects.count(), 1)
        self.assertIn("strength_ceiling", db.ModelConfig.objects.get().legacy_params)
        self.assertNotIn("strength_ceiling", db.ModelConfig.objects.get().params)
        call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        self.assertEqual(db.User.objects.count(), 1)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
    def test_v3_unknown_rir_recovery_and_parameters_survive(self):
        path, _ = self.fixture(modern=True)
        call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        self.assertIsNone(db.WorkoutSet.objects.get().rir)
        self.assertEqual(db.Workout.objects.get().performed_at.hour, 19)
        self.assertAlmostEqual(db.ModelConfig.objects.get().params["half_life_days"], 3.2)
        self.assertEqual(db.User.objects.get().recovery_digest, hashlib.sha256(b"existing-recovery-key").hexdigest())
        self.assertFalse(db.User.objects.get().pool_opt_in)
    def test_ownership_error_rolls_back_everything(self):
        path, _ = self.fixture()
        with sqlite3.connect(path) as conn:
            conn.execute("UPDATE sets SET user_id=99")
        with self.assertRaises(CommandError): call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        self.assertFalse(db.User.objects.exists())
    def test_username_collision_does_not_merge_accounts(self):
        path, _ = self.fixture()
        db.User.objects.create_user(username="legacyuser", password="existing-password")
        with self.assertRaises(CommandError): call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        self.assertFalse(db.Workout.objects.exists())

    def test_json_roundtrip_dry_run_commit_and_replay(self):
        from tracker import services as svc
        from tracker.domain.exporting import backup_json
        path, _ = self.fixture()
        call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        original = db.User.objects.get(username="legacyuser")
        archive = path.parent / "archive.json"
        archive.write_bytes(backup_json(svc.Repository(), original.pk))
        target = db.User.objects.create_user(username="restored", password="separate-password-812")
        call_command("restore_archive", str(archive), username="restored", stdout=io.StringIO())
        self.assertFalse(db.Workout.objects.filter(lift__user=target).exists())
        call_command("restore_archive", str(archive), username="restored", commit=True, stdout=io.StringIO())
        copy = svc.workouts(target)
        self.assertEqual(len(copy), 1)
        self.assertEqual(copy[0].sets[0].weight, 200)
        self.assertEqual(copy[0].sets[0].rir, 2)
        call_command("restore_archive", str(archive), username="restored", commit=True, stdout=io.StringIO())
        self.assertEqual(db.Workout.objects.filter(lift__user=target).count(), 1)
        target.refresh_from_db()
        self.assertTrue(target.check_password("separate-password-812"))

    def test_json_restore_refuses_existing_history(self):
        from tracker import services as svc
        from tracker.domain.exporting import backup_json
        path, _ = self.fixture()
        call_command("migrate_legacy", str(path), commit=True, stdout=io.StringIO())
        user = db.User.objects.get(username="legacyuser")
        archive = path.parent / "archive.json"
        archive.write_bytes(backup_json(svc.Repository(), user.pk))
        with self.assertRaises(CommandError):
            call_command("restore_archive", str(archive), username="legacyuser", commit=True, stdout=io.StringIO())
        self.assertEqual(db.Workout.objects.count(), 1)
