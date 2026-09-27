# AGENTS.md

## project purpose

this repository contains a strength-training application whose central purpose is to turn logged training sessions into useful estimates of strength, fatigue/recovery, and actionable next-session prescriptions.

the project began as a mathematical strength/fatigue model and has evolved into a full-stack application.

current primary stack:

- react native / expo mobile client
- django backend
- django rest framework api
- relational database through django
- render as the intended hosted backend
- git/github as the canonical source of code and durable project state

do not replace the stack or perform a broad rewrite unless explicitly requested.

before assuming directory names or architecture, inspect the repository. preserve the structure that actually exists.

## product principles

the application should favor mathematically meaningful estimates over decorative metrics.

distinguish clearly between:

- latent/current strength
- estimated 1rm
- fatigue
- recovery
- uncertainty
- prescribed training load
- observed session performance

do not collapse these concepts into one number merely because doing so simplifies the ui.

forecasts should ultimately answer a practical question:

> what weight, sets, and reps should the athlete perform next?

estimated 1rm is useful supporting information, but it is not itself an adequate next-session prescription.

avoid false numerical precision. uncertainty should be represented honestly when the model supports it.

## mathematical model

treat the existing mathematical/statistical model as intentional and inspect its implementation before modifying it.

changes involving any of the following require particular care:

- latent-strength estimation
- fatigue or recovery dynamics
- estimated 1rm
- priors
- posterior/calibration logic
- session forecasting
- synthetic recovery simulation
- conversion between predicted performance and working weights

when changing model behavior:

1. state the mathematical assumption being changed.
2. preserve units and parameter meanings.
3. add or update tests where feasible.
4. compare old and new outputs on representative examples.
5. avoid silently changing model semantics to satisfy a ui requirement.

the model should be understandable to a mathematically literate user. prefer explicit statistical assumptions to opaque heuristics.

## prior / calibration design

the application should support a population-informed prior while allowing the athlete's data to dominate as evidence accumulates.

in addition to a general population prior, the intended design includes broad:

- beginner
- intermediate
- advanced

reference priors.

initial user data may be compared with these reference populations so that the athlete begins with a sensible prior appropriate to the neighborhood of their observed performance rather than an arbitrary universal starting state.

this should not become a crude permanent classification. the prior is initialization/information, not destiny.

where possible, make the influence of prior versus observed data inspectable in diagnostics.

## current product requirements

preserve these requirements unless a later explicit instruction supersedes them.

### session logging

a training session requires a date, not a time.

do not introduce a time-of-day requirement unless a feature genuinely depends on it.

### next-session forecast

the primary forecast should be an actionable prescription involving:

- weight
- sets
- reps

the prescribed weight should vary according to the requested or selected set/rep scheme and the model's estimated state.

do not simply return estimated 1rm as the next-session weight.

### synthetic recovery simulation

synthetic recovery output must render as actual user-facing values, text, tables, or visualizations.

raw template expressions, source code, serialization artifacts, or interpolation syntax must never appear in the rendered ui.

### charts

every multi-series graph must make the mapping between plotted series and legend visually unambiguous.

legends, labels, units, and axes should be interpretable without reading source code.

### copy and capitalization

user-facing application copy should use normal english capitalization.

do not force the entire interface to lowercase.

### calibration and diagnostics

calibration and diagnostics should not consist solely of numerical output.

include concise explanations of:

- what is being estimated
- what the prior contributes
- what the athlete's observations contribute
- what uncertainty means
- why a forecast changed

the interface should expose model behavior rather than merely presenting numbers as oracular facts.

### bulk import

excel/spreadsheet bulk session import is an intended project capability.

when modifying data models or session schemas, preserve compatibility with bulk import or update the import path accordingly.

## frontend/backend boundaries

the django backend should remain the canonical location for model/domain logic when that logic must be consistent across clients.

avoid independently reimplementing important mathematical logic in react native unless there is a concrete architectural reason.

when api schemas change:

- update serializers/views as appropriate
- update client-side types/interfaces
- update request code
- update tests
- consider backward compatibility
- check bulk-import behavior

never fix an api mismatch merely by coercing types until the error disappears.

## authentication and networking

the mobile application communicates with the django/drf backend over the network.

when diagnosing authentication or networking problems, distinguish among:

- server binding/reachability
- device versus localhost addressing
- expo networking
- django allowed hosts / cors / csrf behavior
- authentication credentials
- token/session lifecycle
- api permissions

do not weaken authentication globally merely to make a development request succeed.

## deployment

render is the current intended internet-accessible backend deployment target.

development behavior and production behavior should remain separable through configuration/environment variables.

never commit secrets, tokens, passwords, private keys, or production credentials.

## working procedure

at the beginning of a substantial task:

1. read this file.
2. inspect `git status`.
3. inspect the repository structure.
4. read the relevant readme/configuration files.
5. locate the existing implementation before proposing a replacement.
6. read relevant tests.
7. read the project-state/model documentation described below if it exists.

prefer modifying the existing implementation over building a parallel implementation.

keep diffs focused.

do not:

- discard unrelated user changes
- force-push
- reset the repository destructively
- rewrite working subsystems without need
- upgrade dependencies unrelated to the task
- alter database migrations casually
- fabricate api behavior that has not been verified

## verification

after changing code, run the narrowest relevant tests first and then broader checks when practical.

for backend changes, inspect the repository for the canonical commands for:

- django tests
- python tests
- linting/type checking
- migration validation

for frontend changes, inspect the repository for the canonical commands for:

- typescript checking
- linting
- unit/component tests
- expo/react-native validation

do not claim a check passed unless it was actually run.

if a check cannot be run, say why.

## persistent project memory

the repository, rather than any individual chat session, is the durable source of project memory.

use the following files when they exist:

- `docs/project-state.md`
- `docs/model.md`
- `docs/architecture.md`

### `docs/project-state.md`

use this as a concise continuation ledger containing:

- current working functionality
- active bugs
- current task
- recently completed work
- important decisions
- unresolved questions
- next sensible tasks
- relevant test/run commands

after substantial work, update this document when the state of the project has materially changed.

do not turn it into a chronological transcript.

### `docs/model.md`

use this as the canonical human-readable description of the mathematical model.

record important:

- state variables
- equations
- priors
- likelihood/observation assumptions
- parameter meanings
- recovery/fatigue dynamics
- forecasting procedure
- calibration procedure

if implementation and documentation disagree, investigate rather than silently assuming either is correct.

### `docs/architecture.md`

use this for durable architectural information:

- frontend/backend boundaries
- important modules
- api organization
- authentication
- database structure
- deployment
- data flow

keep volatile implementation trivia out of it.

if these files do not yet exist, creating them during an appropriate substantial task is encouraged.

## known areas requiring attention

the following issues/features have previously been identified and should be considered when touching the relevant subsystem:

- synthetic recovery simulation has rendered unprocessed/raw code rather than its intended output.
- next-session forecast has returned 1rm rather than scheme-dependent working weight.
- portions of the ui have incorrectly rendered all text in lowercase.
- graph legends have not clearly identified which visual series corresponds to which data.
- session logging should use date only rather than date plus time.
- calibration/diagnostic output needs more explanatory text.
- population priors should be augmented by beginner/intermediate/advanced reference priors and sensible initialization from early user performance.
- spreadsheet/excel bulk upload is an intended capability.

do not assume every item remains unfixed. inspect current code and behavior before changing it.

## design philosophy

this application is not merely a workout logger.

the valuable part is the combination of:

- mathematically defensible modeling
- useful strength/recovery inference
- actionable programming recommendations
- transparent diagnostics
- low-friction logging

protect that distinction when making product decisions.

simple and correct beats elaborate and inscrutable.

## completion standard

a task is not complete merely because code was generated.

before finishing:

1. inspect the diff.
2. run appropriate checks.
3. verify the behavior relevant to the request.
4. check for unintended frontend/backend contract changes.
5. update durable documentation when the project state or model has materially changed.
6. summarize what changed, what was verified, and anything still uncertain.
