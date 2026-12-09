# StrengthTracker · From workout history to the next working weight

Choosing a working weight gets harder when recent sessions reflect both strength and fatigue. StrengthTracker uses logged sets and reported reps in reserve (RIR) to estimate capacity, quantify forecast uncertainty, and suggest weight, sets, and reps for the next session.

[Open the public demo](https://hermes-kifs.onrender.com/?demo=1) or choose **Demo Mode** on the sign-in screen.

![Synthetic bench press forecast, predictive interval, and recent sessions](docs/demo-overview.png)

## Walk through a training session

1. Open **Home** to see the synthetic lifter's next prescription. Switch between three sets of five and three sets of eight to see how the working weight changes.
2. Open **Log** and choose **Log sample session**. The replay advances by one workout and displays the forecast generated from the updated history.
3. Open **Past** to inspect the recorded sets. **Reset demo** returns to the original history. All demo interactions run locally using bundled outputs from the Python estimator.

## How the forecast works

A two-state filter tracks fresh strength and a fatigue offset. Sets in the same session share some error, so logging three sets cannot eliminate uncertainty about the day. The backend supports parameter calibration, propagates uncertainty into forecasts, and evaluates predictions chronologically. [Mathematics and assumptions](docs/model.md)

## Results and limitations

In a separate historical benchmark on 64 held-out sessions from two lifters, normalized absolute error averaged 8.21% for last session, 6.07% for a five-session mean, 5.83% for an exponentially weighted average, and 6.24% for a dose-driven research model. The target was demonstrated performance under historical training choices. The logs lacked effort labels. We retained the production estimator pending prospective comparisons with observed effort and adherence. Prescription-completion probabilities remain a research objective.

## Reproduce the synthetic example

With the backend environment below activated, run `python build_public_demo.py` from `backend/`. It generates a 24-session seeded history, the two replay snapshots, and an eight-session chronological backtest against last-session and exponentially weighted baselines. [Sample workout CSV](docs/demo-sessions.csv) · [Evaluation design](docs/evaluation.md)

## quick start: local backend

requires python 3.12 and node 24 lts. open a terminal in the extracted project directory.

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

in a second terminal, activate that same virtual environment and run the worker:

```bash
cd backend
source .venv/bin/activate
python manage.py runworker
```

without the worker, logging and history work, but analysis/import jobs remain queued. `python manage.py runworker --once` drains the current queue and exits.

local development uses a new `backend/db.sqlite3`. do not point it at the old streamlit database. the sample `.env` is read by compose, not automatically by plain `manage.py`; export environment variables in your shell for the latter.

## start the mobile client

in a third terminal:

```bash
cd mobile
npm ci
cp .env.example .env
npm start
```

set `EXPO_PUBLIC_API_URL` in `mobile/.env` for the device you are using, then restart expo after changing it:

| client | development api address |
| --- | --- |
| browser on your computer | `http://localhost:8000/api/v1` |
| ios simulator on the backend computer | `http://localhost:8000/api/v1` |
| android emulator on the backend computer | `http://10.0.2.2:8000/api/v1` |
| physical iphone/android device | `http://YOUR_COMPUTER_LAN_IP:8000/api/v1` |

for a physical phone, put both devices on the same network, allow port 8000 through the computer's firewall, and add the computer's lan ip to the backend `ALLOWED_HOSTS` environment variable before restarting it. `localhost` on your phone means the phone, not your computer. on linux, use a physical iphone with the expo go version compatible with sdk 57; the ios simulator requires macos/xcode.

example development backend launch for a phone (substitute your actual ip):

```bash
ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20 python manage.py runserver 0.0.0.0:8000
```

press `w` in expo for web. use `npm run android` or `npm run ios` for an installed emulator/simulator. standalone builds require your own application identifiers, signing, and an https api; the `com.example.strengthtracker` identifiers are placeholders.

register in the app and save the once-only recovery key in a password manager. there is no email-based password reset service. all accounts and histories start empty.

## optional: postgres with docker compose

from the project root:

```bash
cp .env.example .env
# edit .env: choose a database password and appropriate hosts
docker compose up --build
```

this starts postgres, the api, and a separate worker. start the mobile client separately as above. database and private uploads live in named volumes. `docker compose down` retains them; do not use `down -v` unless you intend to erase those volumes.

compose is a local-development configuration, not an internet-facing production deployment. docker execution could not be tested in the supplied workspace; the postgres-backed test job is included in the ci workflow.

## what was converted

| area | implementation |
| --- | --- |
| calculations | pure python domain package with the two-state gaussian filter, smoother, likelihood, calibration, grid uncertainty, profile likelihood, backtest and simulation recovery |
| persistence | django models, checked migrations, owner-scoped reads, transactional saves, soft deletion, revisions and undo |
| mobile interface | overview, log, history, import, model and settings tabs; dark/light themes; local drafts; unit and timezone controls |
| bulk import | native file picker; multiple-sheet mapping; header detection; units, dates, rir/rpe, set counts, wide formats and aliases; chronological preview; atomic commit; skip/merge/replace; undo |
| long operations | durable database-backed jobs, separate worker, progress polling, recent-job recovery after closing the client |
| authentication | django password hashing/validation, short-lived jwt access, rotating refresh tokens, token blacklisting, login lockout and recovery-key reset |
| forecasting | server-generated predictions; immutable saved snapshots; prospective/descriptive scoring distinction; stale-history guards |
| exports | authenticated xlsx, csv and json downloads; native share sheet / web download; formula-safe text |
| legacy data | read-only sqlite-copy command and json-archive restore command, both dry-run by default |

the model was not redesigned during the port. one edge-case correction updates parameter-grid weights for a newly appended, distinctly labelled session that shares the calibration cutoff timestamp. the [mathematical revision report](docs/strengthtracker_mathematical_changes.docx) documents the earlier model changes; the [port model notes](docs/model.md) describe what was retained and the additional correction.

## migrate existing data

read [migration instructions](docs/migration.md) before touching real data. make a consistent backup first, test a dry run, and compare exported session/set counts and spot-check dates and loads before switching apps.

```bash
# from backend/, with its virtual environment active
python manage.py migrate_legacy /absolute/path/streamlit-backup.db
python manage.py migrate_legacy /absolute/path/streamlit-backup.db --commit
```

this copies active history into the new django database and preserves compatible password hashes. first successful login upgrades old hashes automatically. incompatible mathematical parameters are retained for reference, not silently applied to the new model. the original database remains unchanged. old deleted sessions, undo journals and import receipts remain in that backup and are not migrated.

for a json export (including one exported from a postgres-backed streamlit app), register an empty destination account first:

```bash
python manage.py restore_archive /absolute/path/strengthtracker.json --username YOUR_USERNAME
python manage.py restore_archive /absolute/path/strengthtracker.json --username YOUR_USERNAME --commit
```

## try synthetic data

after registering a disposable demo account:

```bash
python manage.py seed_demo --username YOUR_DEMO_USERNAME --sessions 36
```

this adds clearly labelled synthetic sessions to a demo lift, never real-user credentials. refresh the app afterward. the dates begin in 2024; forecasts for today will therefore reflect a long gap.

## bulk spreadsheet workflow

1. choose the workbook/csv from the import tab.
2. inspect each wanted sheet and confirm its header row and field mappings.
3. confirm source units, timezone and date order. leave missing rir unknown unless you deliberately supply a default.
4. add each configured sheet to the batch, then validate.
5. review chronological sessions, row errors and conflicts. every row is checked; the screen displays only the first 100 preview sessions/errors, with a full error download.
6. choose skip, merge or replace; explicitly confirm review, then commit.

the import is all-or-nothing. a stale preview must be regenerated. merge appends sets and can double-count overlapping exports that are not identical chunks; skip is the default. the set-number column is distinct from the set-count column. ambiguous dates are rejected unless you choose their interpretation. blank date/lift forward-filling is optional and resets across blank rows.

limits: 50 mb uploaded file, 512 mb expanded excel archive, 30 configured sheets, 100,000 data rows per sheet, 250,000 expanded sets per batch, and 1,000 sets per lift/session. a 48-hour-old preview expires. at most four pending jobs and 30 retained uploads per account; old uploads can be removed in settings without removing committed sessions. split particularly large batches to reduce memory use and transaction duration.

## tests and api documentation

```bash
cd backend
python manage.py test tracker.tests --noinput
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn --file schema.yml
cd ../mobile
npm test
npm run typecheck
npx expo export --platform all --max-workers 2
```

the public api explorer is at `/api/docs/`; the public openapi schema is at `/api/schema/`, and a generated snapshot is included in `backend/schema.yml`. these expose endpoint definitions, never workout data; authorize with a bearer token to try protected endpoints. see [api conventions](docs/api.md), [architecture/security](docs/architecture.md), and [validation record](docs/validation.md).

## Hosted website on Render

The root [Render Blueprint](render.yaml) builds the Expo web app into the Django image. The website, `/api/v1/`, and `/health/` share one HTTPS provider URL. The existing Expo Go client still uses its configured `EXPO_PUBLIC_API_URL`. For local browser use, run `npm run web` in `mobile` with `EXPO_PUBLIC_API_URL=http://localhost:8000/api/v1` and the local backend.

The Blueprint describes the lower-cost private-testing setup: one paid 0.5 CPU / 512 MB web service with a 1 GB persistent upload disk, paid 0.1 CPU / 256 MB PostgreSQL with 1 GB storage, and free 25 MB Key Value in Virginia. At current [Render pricing](https://render.com/pricing), the baseline is about $13.55/month before other usage. Free Key Value is a cache and loses throttle counters on restart; monitor web memory during imports and analysis. The existing `Hermes` service was created manually, so connect these resources to that service rather than creating a second web service from the Blueprint. A later Blueprint sync needs review against the live settings. Supply a fresh random `SECRET_KEY` of at least 50 characters only in Render's secret settings. Set `DEBUG=0`, `TRUST_PROXY=1`, `MEDIA_ROOT=/data/uploads`, `REGISTRATION_OPEN=0`, and `ENABLE_ADMIN=0`.

The first deployment is review only. Registration returns HTTP 403 and the hosted UI says it is closed. Existing accounts can sign in; create private review accounts as ordinary Django users through an authenticated Render Shell, without granting staff or superuser access. Keep registration closed until the owner explicitly approves opening it. Opening registration later requires changing both the Render `REGISTRATION_OPEN` setting and the web build's `EXPO_PUBLIC_REGISTRATION_OPEN` value in `Dockerfile.render`, then redeploying. Verify the admin route remains unavailable and shared auth/job throttles work before that change. DRF throttling is a shared-cache abuse control, not a strict concurrent rate limit; Render's edge DDoS protection does not provide per-route limits.

The web service starts migrations, the job worker, and Gunicorn. The worker and API share the upload disk because Render disks cannot be mounted by another service. This prevents horizontal scaling and may interrupt service during deploys. Confirm `/health/`, root asset loading, sign-in, date-only logging, a completed forecast and import job, and authenticated export on the provider URL before inviting users. Check at phone, tablet, and desktop widths. The browser keeps tokens in memory, so a reload requires sign-in again.

Paid Postgres has point-in-time recovery; the upload disk has daily snapshots. These recover different data and must be checked separately. Before a risky release, record a logical database export and a copy of private uploads outside Render, then test restoration in isolation. For code-only rollback, restore the prior Render deploy. For data recovery, restore a new Postgres instance and separately restore the appropriate disk snapshot; reconcile uploaded files with database records before reopening writes. Never delete the current database or disk during a routine rollback.

## before deployment

use postgres, a properly configured https reverse proxy, `DEBUG=0`, a fresh random secret key of at least 50 characters, explicit allowed hosts/cors origins, scheduled backups, monitored workers and a shared edge rate limiter. do not expose django's development server or the compose database publicly. consult [django’s deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

local drafts are account-scoped but not encrypted; native refresh tokens use [expo securestore](https://docs.expo.dev/versions/latest/sdk/securestore/). web tokens are memory-only. logged data and uploads are sensitive: device locks, host/disk encryption, transport security, retention and deletion policy remain deployment responsibilities.

the website is deployed on render. no native device/simulator run, full visual acceptance test, app-store build, complete hosted workout/import/forecast/export smoke pass or external security audit has been completed. model outputs are uncertain estimates, not clinical or physiological measurements.

## Further reading
[Architecture](docs/architecture.md) · [Mathematical model](docs/model.md) · [Evaluation and priorities](docs/evaluation.md)
