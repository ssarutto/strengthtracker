# Validation record

## December 9, 2026 - editable demo

An anonymous Django client submitted the bundled weights and reproduced both original forecasts. Increasing a past set by 20 lb changed the estimated fresh capacity and replay chart. Removing a required set returned HTTP 400. OpenAPI validation, nine mobile tests, TypeScript and the Expo web export passed.

## December 9, 2026 - public demo release f5bb8e8

GitHub release checks passed. The hosted demo showed the shared Home charts and the December 9 workout. Logging the workout advanced the replay to 24 sessions. This check covered the browser demo. [Release checks](https://github.com/ssarutto/strengthtracker/actions/runs/48353751959)

## September 2026 - initial platform validation

validated on 2026-09-05â€“06 using python 3.12.13, node 24.19.0 and npm 11.9.0. pinned direct backend dependencies are in `backend/requirements.txt`; the resolved mobile dependency graph is in `mobile/package-lock.json`.

| check | result |
| --- | --- |
| django suite | 48 tests passed, including domain/parser regressions, authenticated api integration and migration tests |
| client validation and dependency compatibility | 6 tests passed |
| reproducible mobile install | clean `npm ci` completed; client tests, typecheck and all three platform exports passed afterward |
| npm dependency audit | zero reported vulnerabilities in the resolved production dependency graph on 2026-09-06; this is not a comprehensive security audit |
| typescript | `tsc --noEmit` passed |
| ios javascript/hermes export | successfully bundled |
| android javascript/hermes export | successfully bundled |
| web production export | successfully bundled |
| expo dependency compatibility | offline bundled-version check passed; no live react native directory validation claimed |
| django migration consistency | no missing migrations detected |
| openapi | generated and validated with `--fail-on-warn` |
| production-mode django deployment checks | no errors with a temporary random secret and explicit test host; the optional hsts-preload warning remains because this template does not opt a domain into preload; development defaults intentionally produce security warnings |

## what the tests cover

- multivariate gaussian block likelihood against an independent density calculation.
- elapsed-time noise semigroup, covariance positive semidefiniteness and scale equivariance.
- initialization, excluded-set workload, shared session noise floor and smoother cross-covariance gain uncertainty.
- causal filtering, prefix-only backtest parameter selection, grid normalization, revised-history fallback and same-timestamp posterior-weight updates.
- spreadsheet aliases, wide sets, units, rep schemes, ambiguous dates, decimal commas, separate time columns, daylight-saving errors, unknown rir and contradictory set ordering.
- a 1904-epoch workbook and actual multi-sheet xlsx upload â†’ inspection â†’ queued preview â†’ queued commit.
- 10,000 unsorted source rows expanded to 30,000 sets across 1,000 chronologically ordered sessions. this is a parser correctness exercise, not a maximum-load throughput benchmark.
- api owner isolation for lifts, workouts, uploads, previews, jobs, forecasts and undo operations.
- required idempotency headers, identical retries, changed-body conflicts, optimistic edits/deletes and undo guards.
- import duplicate receipts, merge/replace/undo restoration, stale-preview refusal, row-error refusal and injected mid-batch atomic rollback.
- protection against deleting an upload while its commit is pending; deleting a completed source upload leaves committed workouts intact.
- server-generated immutable forecasts, replayed saves, stale history/configuration rejection and apply-calibration convergence checks.
- rotating/blacklisted refresh tokens, recovery revocation of old access/refresh, password validation and account lockout.
- source-unchanged legacy migration, hash upgrade, null rir, compatible parameter preservation, ownership failure rollback and username collision refusal.
- json archive dry run, committed restoration, replay and rejection of an occupied destination.
- empty exports, formula-safe excel strings and omission of credential material from json profiles.

## dependency compatibility fixes

expo's xcode helper is scoped to `uuid` 11.1.1, a patched version identified in the [maintainer advisory](https://github.com/uuidjs/uuid/security/advisories/GHSA-w5hq-g745-h8pq). the helper's v4 uuid interface is explicitly tested.

react navigation 7 uses the old commonjs `query-string` namespace. a three-line local adapter forwards that namespace to upstream `query-string` 9.5.1, which resolves `decode-uri-component` 0.5.0. this removes the older decoder flagged by npm's advisory data without changing the react navigation or expo major version. parsing, stringifying and malformed-percent handling are tested. the adapter contains no copied decoder implementation; keep `mobile/vendor/query-string-compat` with the project. dependency overrides and the exact graph are recorded in the package manifest/lockfile.

## not verified here

there was no android emulator, ios simulator or physical-device run. metro export verifies compilation/bundling, not native permissions, file-picker behavior, share sheets, keyboard layout or touch ergonomics. the supplied browser could not open the workspace's localhost preview, so no completed rendered-ui acceptance test is claimed.

## manual acceptance checklist before using real data

1. run the api and worker, launch on the actual phone, register a disposable account and save its recovery key.
2. log a kg session, confirm the displayed/history values, close/reopen a draft, edit, delete and undo.
3. import a small real-format workbook copy with deliberately shuffled dates; inspect mapping, units, errors and session labels, then commit and undo.
4. verify private file picking/sharing on ios/android and the web client. test a network interruption during a save and retry unchanged.
5. seed synthetic history, run calibration/forecast/backtest jobs, close/reopen the app, and recover their results from settings.
6. sign into a second account and verify that no first-account history or drafts appear. sign out and test recovery in the disposable account.
7. test the migration on a backup copy and compare counts/dates/loads before cutover.
8. run the postgres ci job and deployment checklist on the intended server, then verify backup restoration and interrupted-worker recovery.
