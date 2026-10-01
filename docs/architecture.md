# architecture, security and operational boundaries

## components

The hosted website is an Expo static web export served by Django and WhiteNoise from the same origin as `/api/v1/`. `Dockerfile.render` builds the web bundle and `backend/config/urls.py` serves its entry page; static assets live in `backend/web_dist` inside the image. Private uploads remain outside that tree on a Render persistent disk. The existing Hermes web service runs Gunicorn and the database worker together so both can read those uploads. Paid Render Postgres stores application records; free Render Key Value backs the shared Django cache used by API throttles. Key Value is volatile and may lose throttle counters on restart. The lower-cost private-testing deployment uses 0.5 CPU and 512 MB of web memory, 0.1 CPU and 256 MB for PostgreSQL, 1 GB of database storage, and a 1 GB upload disk. Production settings close registration and disable the admin URL until the owner reviews the site. Native clients continue to use `EXPO_PUBLIC_API_URL`.

the mobile client contains forms, presentation, local drafts and api calls. the server alone calculates estimates, applies model settings, resolves ownership and commits data. no scientific calculation is duplicated in javascript.

| component | responsibility |
| --- | --- |
| `mobile/src/screens/` | logging/editing, history, charts, forecasts, import review, diagnostics and account settings |
| `mobile/src/api.ts` | authenticated requests, refresh rotation, retry after expired access, account-generation guards |
| `backend/tracker/domain/` | framework-independent model, parser and export functions |
| `backend/tracker/services.py` | domain/orm conversion, idempotency, versions, import transactions and undo |
| `backend/tracker/jobs.py` | durable job claim, analysis, preview validation and batch commit |
| `backend/tracker/models.py` | relational ownership, session/set constraints, audit revisions, forecasts and queue |
| `backend/tracker/schema.py` | explicit openapi annotations |

## ownership and writes

a lift belongs to one account. workouts inherit ownership through their lift, and sets inherit it through their workout. there are no client-supplied owner fields on workout or set serializers. uploads, previews, jobs and operations have account ownership checked at every lookup. scientific cohort fitting returns aggregate parameters, not another lifter's history.

every normal history mutation runs in one transaction, locking the account row on postgres. sqlite development transactions use `IMMEDIATE` and a 30-second busy timeout. a unique active `(lift, performed_at, session_tag)` constraint stops duplicate sessions; set ordinals are unique within a workout. all calculations use a chronological reconstruction, not database insertion order.

an idempotency key identifies one request body. repeating the identical request returns the recorded outcome; reusing the key with another body returns 409. workout updates/deletes require the version displayed to the client. a successful edit increments that version. undo refuses to overwrite a later edit or a conflicting session.

imports first produce an immutable preview with the account's history version. commit requires no intervening history/lift mutation and a preview younger than 48 hours. the whole batch, its import receipts and its undo revisions commit together. injected mid-batch failures are tested for rollback. notes-only manual edits preserve import receipts; changing the set content invalidates those receipts. replacement/undo restore prior receipt state.

## jobs and interruption

the worker atomically claims `queued → running` using a compare-and-swap database update. multiple workers cannot claim the same queued row. status, result and progress persist independently of the phone. the app polls at roughly two-second intervals and lets users reopen recent jobs in settings.

workouts/configuration are fingerprinted at analysis submission. a worker rejects changed inputs. applying calibration or saving an immutable forecast rechecks the fingerprint and configuration version under the account lock; the client cannot submit invented prediction numbers as the saved forecast.

a killed worker can leave a job marked running. jobs are not automatically stolen on a speculative timeout: a long simulation might still be computing. after confirming that its worker stopped, an operator can recover a specific job:

```bash
python manage.py recover_jobs JOB_UUID --worker-stopped
python manage.py runworker
```

recovered import commits use the same operation key, so a crash after the data transaction committed but before the job status was saved does not import the batch twice. failed validation requires correcting inputs and submitting a new job, not blindly requeuing the old one. expired or stale previews must be rebuilt.

there is no redis/celery requirement in this version. a database queue is adequate for the supplied single-host starter. multiple api/worker containers require the same postgres database and private file storage. use a monitored task system/object store if scaling beyond this deployment pattern.

## authentication

accounts use django password hashing and validators, with a minimum length of 10. legacy pbkdf2-sha256 hashes are converted without knowing the password; django upgrades their work factor at successful login. five failed login/recovery attempts lock the account for 15 minutes, and unauthenticated endpoints have request throttles.

access jwt lifetime is 10 minutes; refresh lifetime is seven days. refresh rotates and blacklists the old token. logout revokes the supplied refresh token; an already-issued access token can remain usable until its ten-minute expiry. password recovery changes the password hash, which invalidates both old access and refresh tokens. recovery keys are high-entropy random values, stored as sha256 digests and shown once; rotating a key requires the current password. they are not exported in json archives.

native refresh tokens use securestore. access tokens remain in memory. the web client does not put either token in localstorage or sessionstorage; a browser reload requires signing in again. requests from an old account generation cannot update the client after logout/account switching.

failed network access at startup does not erase a stored native refresh token. workout drafts are scoped by account, lift, unit and edit target, but asyncstorage is not encrypted. clearing drafts affects only that account's local keys, not server data.

## privacy and production duties

this is not a completed production security audit. before exposing it to others:

- set `DEBUG=0`, a fresh secret, explicit hosts and cors origins; terminate https at a trusted proxy.
- only set `TRUST_PROXY=1` when that proxy strips and sets forwarded-protocol headers itself.
- add shared edge throttling. the default django cache throttles are per process, not a distributed abuse-prevention system.
- restrict django admin to trusted operators; admin actions can bypass the application-service audit workflow. use the app/api for ordinary workout edits.
- keep uploaded files private. this project deliberately supplies no public media-serving route.
- encrypt host disks/backups, set a retention policy, protect logs, and make access/deletion procedures explicit.
- monitor queue age, failures, database size, disk capacity and worker memory. numerical routines are cpu work, not async network work.
- back up postgres/sqlite consistently plus private media. a json export omits secrets, tombstones, revision journals and import receipts and is not a full backup.
- test restore and rollback on copies before migration, and run the postgres ci job and real-device acceptance checks.

exports are authenticated and synchronous; very large excel exports may need a longer request timeout or a future queued-export implementation. calibration/profile/backtests currently reject histories over 2,000 lift sessions rather than silently truncate them. the overview plots the last 300 modeled sessions while estimating from the full history. the model tab exposes only deliberate, user-triggered fitting; it does not continuously refit in the background.

the supplied compose health check is intended for local `DEBUG=1` operation. production https/proxy deployments must adapt health checks, ingress, file storage and worker supervision to their host; compose is not a one-command production security configuration.

official references: [django 5.2 documentation](https://docs.djangoproject.com/en/5.2/), [drf documentation](https://www.django-rest-framework.org/), [simplejwt settings](https://django-rest-framework-simplejwt.readthedocs.io/en/latest/settings.html), [expo sdk documentation](https://docs.expo.dev/versions/latest/).
