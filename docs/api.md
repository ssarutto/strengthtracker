# api conventions and examples

base path: `/api/v1/`. authenticated requests use `Authorization: Bearer ACCESS_TOKEN`. request/response json uses snake_case. weights are pounds in all server responses; manual workout requests explicitly name `unit`. times are iso 8601; a naive manual time is interpreted in the account's configured timezone.

lists use `?limit=40&offset=0` and return `count`, `next`, `previous`, `results`. workout history is newest-first for presentation; the scientific engine reconstructs oldest-first sessions. requests use a trailing slash.

| method/path | purpose |
| --- | --- |
| `POST auth/register/`, `auth/login/`, `auth/recover/` | account entry; recovery also requires the once-only recovery key |
| `POST auth/refresh/`, `auth/logout/` | rotate or blacklist the refresh token |
| `GET/PATCH me/` | units, timezone, aggregate-sharing consent |
| `POST auth/recovery-key/` | rotate recovery key after current-password confirmation |
| `GET/POST lifts/`, `GET/PATCH lifts/{id}/` | own lifts; names unique within account |
| `GET/PATCH lifts/{id}/config/` | settings, with optimistic configuration version |
| `GET lifts/{id}/overview/` | current conditional estimate, plot data, retrospective gain and saved-forecast scoring |
| `POST lifts/{id}/analyze/` | queue forecast, projection, calibrate, profile, backtest or simulation |
| `POST lifts/{id}/apply-calibration/` | apply completed, converged calibration with unchanged inputs |
| `GET/POST workouts/`, `GET/PUT/DELETE workouts/{id}/` | list, create, read, replace, soft-delete; `?lift=id` filter |
| `POST operations/{uuid}/undo/` | undo an eligible workout/import mutation |
| `GET jobs/`, `GET jobs/{uuid}/` | persistent job status, result and progress |
| `GET/POST uploads/` | own retained upload list / multipart upload |
| `POST/DELETE uploads/{uuid}/inspect/` | inspect sheet / delete private source upload and previews |
| `POST imports/preview/` | queue full validation for selected sheet configurations |
| `POST imports/{preview_uuid}/commit/` | queue atomic chronological import |
| `GET imports/{preview_uuid}/errors/` | download all row errors |
| `GET/POST forecasts/`, `GET forecasts/{uuid}/` | own immutable snapshots; create only from a completed forecast job |
| `GET exports/xlsx/`, `exports/csv/`, `exports/json/` | authenticated file downloads |

## idempotency and errors

workout create/update/delete, undo, job submission and import submission require an `Idempotency-Key` header of 8–100 characters. use a uuid. retry an unchanged submission with the same key after an uncertain network result; choose a new key after changing the body. the result includes an operation id for undoable mutations.

400 means validation failed, 401 means authentication expired/failed, 404 also hides another account's resources, and 409 means stale state or an idempotency/conflict mismatch. The first hosted release returns 403 from `auth/register/` while registration is closed for review; login remains available. 202 means a job was accepted, not that the calculation/import succeeded. inspect the job until `succeeded` or `failed`. worker errors are returned in `error`; unexpected server internals are not exposed.

## log a workout

```json
{
  "lift_id": 1,
  "performed_at": "2026-09-01",
  "session_tag": "daily",
  "notes": "paused first reps",
  "unit": "kg",
  "sets": [
    {"weight": 100, "reps": 5, "rir": 2, "set_type": "work", "include_in_estimate": true},
    {"weight": 100, "reps": 5, "rir": null, "set_type": "work", "include_in_estimate": true}
  ]
}
```

Manual logging sends a YYYY-MM-DD date. The server interprets it at midnight in the account's profile timezone. A date whose local midnight is ambiguous or skipped by a timezone transition is rejected with a clear error. Existing timestamp inputs remain accepted for older clients and bulk-import compatibility. On edit, a date-only value matching the stored local date preserves the original timestamp; changing the date assigns the new local midnight.

`PUT workouts/{id}/` replaces the full session and also requires its current `version`. `DELETE` uses `{"version": 3}`. the server renumbers sets in array order. `null` rir is unknown; it does not become zero or an eligible observation.

## analysis jobs

```json
{"kind": "forecast", "options": {"target": "2026-09-10T18:00:00-04:00", "reps": 5, "rir": 2, "count": 3, "session_tag": "daily"}}
```

forecast targets must be in the next 365 days. the reference scheme requires rir ≤ 4 and reps + rir ≤ 10. save a completed result with `POST forecasts/` and `{"job_id":"..."}` before the target time passes. saved results cannot be edited; repeated saves for the same job return the same snapshot.

completed forecast jobs include `result.prediction.prescription` with `weight_lb`, `low_lb`, `high_lb`, `sets`, `reps`, `rir`, and a `note`. working load is derived on the server from the selected reps/rir and the capacity prediction; `mean`, `low`, and `high` remain capacity estimates. the client rounds the displayed load to a 5 lb or 2.5 kg increment. set count changes predictive uncertainty and prescribed volume, not the mean per-set load.

```json
{"kind": "calibrate", "options": {"fields": ["half_life_days", "b_fraction"], "points": 11, "population": false}}
```

allowed advanced fit fields are `strength_rw_sd_fraction`, `fatigue_stationary_sd_fraction`, `session_sd_fraction`, `set_sd_fraction`, and `rir_sd_reps`, in addition to the default two. grid points per axis: 7–21. calibration needs at least six eligible sessions. apply with `POST lifts/{id}/apply-calibration/` and the completed job id; failed convergence or revised inputs are rejected.

other kinds: `profile` accepts `fields` and `points`; `backtest` accepts `holdout`, `tune` and `fields`; `simulation` accepts `runs` (1–100), `sessions` (12–120) and `misspecified`; `projection` accepts `interval_days`, future session `count` and optional fixed `dose` (otherwise recent average).

## spreadsheet preview and commit

upload multipart field `file`. inspect with `{"sheet":"training","header_row":null,"last_row":0}`. api header rows are zero-based; the mobile ui shows one-based excel row numbers. `last_row=0` means all available rows. inspect returns inferred mappings, actual columns and the first eight source rows.

```json
{
  "upload_id": "UPLOAD_UUID",
  "sheets": [{
    "sheet": "training",
    "header_row": 0,
    "last_row": 0,
    "mapping": {"date":"Date","lift":"Exercise","weight":"Load","reps":"Reps","rir":"RIR","sets":"Sets","session":"Session"},
    "unit": "kg", "tz": "America/New_York", "date_order": "month/day",
    "fill_context": false, "decimal_comma": false, "wide": false,
    "default_rir": null, "lift_aliases": {"bench":"bench press"}
  }]
}
```

mapping fields: `date`, `time`, `lift`, `weight`, `reps`, `rir`, `rpe`, `sets`, `set_number`, `session`, `notes`, `unit`, `set_type`, `include`, `scheme`. do not confuse the mapping field `session` with the workout field `session_tag`. `sets` expands repeated sets; `set_number` orders explicitly enumerated sets. `scheme` can parse values such as `3x5`. wide mode detects numbered weight/reps/rir/rpe groups automatically.

units are resolved in order: explicit load suffix, mapped unit cell, load-column heading, fallback unit. rir/rpe contradictions are errors. default rir is an explicit imputation option. date order can be `unambiguous`, `month/day`, or `day/month`.

after preview succeeds, its result contains `preview_id`, summary, warnings, sample sessions and errors. send `{"policy":"skip"}` (or `merge` / `replace`) to the commit route. a source fingerprint catches exact imported chunks, but differently structured overlapping exports are not universally deduplicatable; review merges carefully.

## Public demo replay

`POST /api/v1/demo/replay/` accepts a `weights` array with one list of set weights per sample session, in chronological order. Each load must be 5–1,000 lb. The server supplies the sample dates, reps and RIR and returns two model snapshots, before and after the final workout. The endpoint works without an account and stores no edits.
