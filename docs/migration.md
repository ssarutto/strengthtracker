# migrating without overwriting the old app

## first make a consistent backup

stop writes in streamlit and make a consistent sqlite backup using sqlite's backup facility (or stop the app and ensure there is no outstanding wal transaction before copying files). preserve the original file and a second copy elsewhere. for postgres, preserve a database backup and use the streamlit json export for the per-account path below.

django must use a new schema/database. merely changing `DATABASE_URL` to the old streamlit database is not a supported migration.

## sqlite account migration

from the backend directory with the virtual environment active:

```bash
python manage.py migrate
python manage.py migrate_legacy /absolute/path/old-backup.db
```

the command opens the source with sqlite `mode=ro` and performs the destination work inside a transaction that is rolled back by default. it validates ownership and reports counts. when the dry run is correct:

```bash
python manage.py migrate_legacy /absolute/path/old-backup.db --commit
```

| old data | destination behavior |
| --- | --- |
| usernames | lowercased; case-insensitive collisions abort instead of merging accounts |
| password salt/hash/iteration count | converted to django pbkdf2 encoding; existing password works; work factor upgrades at login |
| recovery-key digest | retained when present; old installations without a recovery key can rotate one in settings after login |
| lifts | account-owned, normalized-name duplicates coalesced |
| active workouts and sets | copied and ordered chronologically; same lift/time/label records coalesced |
| timestamps | v3 utc timestamps retained; legacy date-only records interpreted at midnight utc, matching the revised streamlit migration |
| nullable/fractional rir | retained when the source supports it; no unknown-to-zero imputation |
| warm-up and inclusion flags | retained; pre-v3 rows default to work/included |
| compatible model configuration | retained, including a saved parameter grid |
| incompatible pre-v3 model parameters | preserved in `legacy_params`; new model starts with its defaults |
| immutable forecasts | snapshots and original issue/target times copied |
| population-sharing choice | reset to off; requires fresh consent |
| old tombstones, undo journals and import receipts | remain in the source backup; not copied |

source checksum + old user id are recorded. replaying the same backup skips already migrated accounts. a changed backup has a different checksum and will not silently merge into previously migrated usernames. this is a one-time cutover tool, not ongoing synchronization.

## json archive restore

use this if you have only the exported json or the streamlit app used postgres. first register the target account in the new app, retain its password/recovery key, and leave the account empty:

```bash
python manage.py restore_archive /absolute/path/strengthtracker.json --username YOUR_USERNAME
python manage.py restore_archive /absolute/path/strengthtracker.json --username YOUR_USERNAME --commit
```

the archive must use pounds internally and be no larger than 100 mb. account credentials are not in it and are never restored. workouts, compatible configurations, mapped forecasts, timezone and units are restored; sharing resets to off. the destination must have no workouts, model configuration or forecasts. the command does not overwrite an existing history. repeated restoration of the same archive to that account is a no-op.

very unusual archives containing forecasts whose lift has no exported workout cannot establish the old lift-id mapping; they are rejected transactionally. use the sqlite route if available rather than guessing a mapping. do not edit the source archive to evade validation without understanding the discrepancy.

## verify before switching

- compare account/lift/session/set counts, allowing for deliberate coalescing of old duplicate same-session records.
- spot-check heavy/light loads, pounds/kilograms, unknown rir, warm-ups, notes, session labels and timezone boundaries.
- compare the exported model results on representative lifts; incompatible pre-v3 models intentionally do not share the revised model's predictions.
- sign in with existing credentials for sqlite migrations; verify recovery-key handling.
- export the new account and keep the old backup until the new workflow is trusted.
- stop writing to the old app after cutover; running two independent histories is not synchronization.

no uploaded production database was available or migrated during this conversion. the included migration tests use synthetic legacy databases and verify that source bytes remain unchanged.
