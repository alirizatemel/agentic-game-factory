# Agentic Game Factory

A reusable, cloud-first game production pipeline. Project Mansion, an original
Windows PC psychological-horror game, is the first reference project.
The Foundation slice runs a mock production task through human review; it
does not contain a game, call an AI API, or provision infrastructure.

## Run the Foundation slice

Python 3.11+; nothing to install. Commands start separate processes and use
the same SQLite file. Run from the repository root (use `python3` on Unix
if `python` is unavailable). The example uses an empty database, so the
first job ID is 1. For other databases use the ID returned by `submit`.

```sh
python -m game_factory --db mansion-demo.sqlite3 submit --key entrance-001 --brief "Draft a Victorian entrance hall with one unexplained spatial change."
python -m game_factory --db mansion-demo.sqlite3 run 1
python -m game_factory --db mansion-demo.sqlite3 show 1
```

Inspect the JSON artifact and copy its SHA-256 into the review command.
A second `run` before review leaves the job waiting and produces no new
artifact. To reject, use `reject` instead of `approve`; a rejection is
terminal in this slice.

```sh
python -m game_factory --db mansion-demo.sqlite3 review 1 approve --sha256 REPLACE_WITH_ARTIFACT_HASH --note "It communicates the change through the environment."
python -m game_factory --db mansion-demo.sqlite3 run 1
python -m game_factory --db mansion-demo.sqlite3 show 1
```

Resubmitting the same request key and inputs returns the original job.
Reusing the key with different inputs fails. To try bounded retries, use
a new key and `--fixture fail-first` or `--fixture always-fail`; each
`run` consumes at most one generation attempt. Exhausting three attempts
returns exit code 1; a validation or state error returns 2.

## Backend foundation (Phase 3 / Step 18)

The original CLI and SQLite database still work. The domain and application
are now separate from the storage and CLI layers, with no additional
dependencies. See [backend boundaries and acceptance checks](docs/backend-foundation.md).
The control center remains the approved mock-driven frontend. Step 19 adds
an optional local-only FastAPI server; Step 20 adds optional PostgreSQL storage.
Real providers remain deferred.

## Run the local API (Phase 3 / Step 19)

The HTTP server is optional; the existing CLI still uses only the standard
library. On Windows PowerShell, from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m game_factory.api
```

Open http://127.0.0.1:8000/docs for Swagger UI, or
http://127.0.0.1:8000/health for liveness. The server binds to loopback only,
uses the deterministic mock, and defaults to a separate
`factory-api.sqlite3` file. It is **not authenticated**; never expose it.
Swagger UI assets use the FastAPI default public CDN; the API and
`/openapi.json` work without that CDN. See [API details](docs/backend-api.md).

## PostgreSQL persistence (Phase 3 / Step 20)

SQLite remains the default; PostgreSQL is explicit and requires local setup.
See [PostgreSQL setup, migrations and acceptance checks](docs/backend-postgres.md)
for the database, DSN, migration command, integration tests, and CLI/API usage.
No automatic SQLite data transfer or fallback occurs.

## Project orchestration (Phase 3 / Step 21)

PostgreSQL projects register immutable DAG plans with agents and tasks linked
to Foundation jobs. See [project DAG quickstart](docs/backend-orchestration.md)
for migration v2, the example plan, ready-task selection and review gates.
No automatic dispatch or workers are running.

## Local mock worker coordination (Phase 3 / Step 22)

PostgreSQL migration v3 adds durable attempt leases and fencing. Local HTTP
claim/heartbeat/result operations and a one-shot mock worker are documented in
[worker lease quickstart](docs/backend-workers.md). No remote worker, paid
provider, public hosting or autonomous polling is enabled.

## Project task lifecycle (Phase 3 / Step 23)

Migration v4 adds retry cooldown, absolute worker deadlines, terminal cancellation
and persistent project pause/resume. See [lifecycle controls](docs/backend-lifecycle.md)
for rules, local API and acceptance checks. Standalone Foundation retries remain immediate.

## Project events and snapshots (Phase 3 / Step 24)

Migration v5 adds a transactional, ordered project event log, a consistent
redacted snapshot, and JSON/SSE replay with cursor recovery. See
[project events and SSE](docs/backend-events.md) for local acceptance checks
and the consumer contract. Control Center integration remains Step 28.

## Immutable artifact registry (Phase 3 / Step 25)

Migration v6 preserves immutable mock JSON outputs, digest-bound reviews and
revision lineage. Rejected project or standalone PostgreSQL jobs may explicitly
request a new revision within their original attempt budget. See
[artifact registry](docs/backend-artifacts.md). SQLite retains its original
single-artifact workflow. No real file uploads or external generation.

## Verify

```sh
python -m unittest discover -s tests -v
```

The suite drives the CLI in separate processes, including concurrent replay,
restart, reject, wrong-artifact review, retry exhaustion, and rejection of a
non-mock provider. Run tests locally on Python 3.11+; Windows and Linux results must be recorded separately. GitHub Actions is not used.

## Engineering policies

- Public GitHub repo; one issue and small, reversible commits per approved
  step. Routine development commits go directly to main after available local
  checks; use a branch and PR for large or risky changes. The product owner
  reviews each step before the next starts. Autonomous production workers
  never receive repository integration or merge authority.
- Do not commit secrets, personal records, worker credentials, generated
  databases or production binaries. Keep future large assets in an approved
  Git LFS or artifact store with access and cost controls.
- Use English code and technical docs, stable formats, small reversible
  changes and tests for new state transitions.
- The local CLI is single-host and has no authentication. Do not expose it
  as a service or share its SQLite file over a network.
- Real providers are unavailable here. Do not add or activate billed
  adapters, hosted services or paid runner capacity before owner approval.
  Future CI uses Jenkins on the owner's computer; no hosted runners.

For the planned repository boundaries, see [repository layout](docs/repository-layout.md). The [approved target architecture](docs/architecture-target.md) supersedes conflicting Foundation plans.

Start with the [architecture](docs/architecture.md) and [workflow ADR](docs/adr/0001-mock-first-workflow.md).
