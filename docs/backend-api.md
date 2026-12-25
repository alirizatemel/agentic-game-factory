# Local Foundation API — Phase 3 / Step 19

Status: implementation ready for owner review. Step 18 accepted on 2026-12-25.

## Scope

FastAPI is a transport adapter over the existing WorkflowService, not a new
orchestrator. The local SQLite schema, mock production behavior, review
digest, retry ceiling and CLI semantics are preserved. New domain error
subtypes preserve the messages while enabling HTTP status mapping.
No project/DAG endpoints, worker leases, auth, live frontend, real AI,
PostgreSQL, SSE, public hosting or external provider calls yet.

## Run locally

Python 3.11+ (Windows PowerShell, repository root):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m game_factory.api
```

On Linux use `.venv/bin/python` instead of the Windows executable.
Use Ctrl+C to stop. To select a different port or local database file,
use `python -m game_factory.api --port 8001 --db custom.sqlite3` with
the venv interpreter. Default database is `factory-api.sqlite3`, distinct
from the CLI default. Use the identical explicit path for CLI/API interop
if desired. Never commit database files.

- Liveness: http://127.0.0.1:8000/health
- Interactive Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json
- Versioned contract snapshot: [foundation-api-v1.openapi.json](../contracts/foundation-api-v1.openapi.json)

Swagger UI uses FastAPI's default public CDN for its browser JS/CSS.
The actual API and OpenAPI JSON do not require that network access.
The health route does not touch the database and is not a readiness probe.

## HTTP contracts

| Method | Route | Success |
| --- | --- | --- |
| GET | /health | 200, mock liveness |
| POST | /api/v1/jobs | 201 new job, 200 replay |
| GET | /api/v1/jobs/{job_id} | 200 job, artifact and audit |
| POST | /api/v1/jobs/{job_id}/run | 200 state (including retry exhaustion) |
| POST | /api/v1/jobs/{job_id}/review | 200 approved/rejected |

Run the local sequence (PowerShell in another terminal):

```powershell
$base = 'http://127.0.0.1:8000/api/v1/jobs'
$key = 'step19-' + [guid]::NewGuid().ToString('N')
$job = Invoke-RestMethod -Method Post -Uri $base -ContentType 'application/json' -Body (@{key=$key;brief='Design an entrance hall';provider='mock'} | ConvertTo-Json)
$url = "$base/$($job.id)"
Invoke-RestMethod -Method Post -Uri "$url/run" -ContentType 'application/json' -Body '{}'
$view = Invoke-RestMethod -Uri $url
$view.artifact
```

Only if the mock artifact is acceptable, manually approve using its actual
digest, then run again:

```powershell
Invoke-RestMethod -Method Post -Uri "$url/review" -ContentType 'application/json' -Body (@{decision='approve';sha256=$view.artifact.sha256;note='Reviewed local mock'} | ConvertTo-Json)
Invoke-RestMethod -Method Post -Uri "$url/run" -ContentType 'application/json' -Body '{}'
Invoke-RestMethod -Uri $url
```

Expected states: queued → awaiting_review → approved → complete. A retry
budget exhaustion is a valid workflow outcome (HTTP 200 with failed state),
not an HTTP transport exception. The API returns typed error envelopes
(`error.code`, `error.message`, `error.issues`); specific job-not-found
404, workflow-conflict 409, validation 422, wrong content-type 415,
cross-origin mutation 403 and storage-unavailable 503. Validation does
not echo raw values or DB paths. Invalid Host is rejected at the HTTP
middleware boundary (400).

## Safety boundary

The launcher binds to 127.0.0.1 only, disables proxy headers and WebSockets,
restricts Host to localhost/127.0.0.1, requires JSON for mutations and blocks
cross-origin browser mutations. No CORS or public hosting. These are local
development safeguards, **not authentication or authorization**. Do not run
this app under an externally bound ASGI host, reverse proxy, tunnel or shared
machine. Any local process may invoke it. Artifact approval remains an
unauthenticated local mock action, never production integration.

## Verification

The pinned requirements file includes optional HTTP testing dependencies.
The original 18 Foundation tests still run without them; ten HTTP tests
are explicitly skipped without the optional install. To accept Step 19,
install the requirements into the venv, run all 28 tests without skips,
and verify local health/docs. The committed OpenAPI snapshot is checked
against the generated schema in tests. Regenerate it deliberately if the
contract changes:

```sh
python -c "import json; from pathlib import Path; from game_factory.api.app import create_app; Path('contracts/foundation-api-v1.openapi.json').write_text(json.dumps(create_app(Path('factory-api.sqlite3')).openapi(), ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')"
```

No paid API, hosted Actions or infrastructure is needed. Step 19 was owner-approved. Step 20 adds opt-in PostgreSQL with the same
HTTP contract; see [PostgreSQL setup](backend-postgres.md). Step 22 extends
that contract with local worker claim, heartbeat and result routes, documented
in [worker leases](backend-workers.md). Step 23 adds [lifecycle controls](backend-lifecycle.md)
and an absolute timeout on worker attempts.

Step 24 adds the PostgreSQL-only [project snapshot, event pages and SSE stream](backend-events.md). These redacted projections do not replace the existing job or director contracts.

Step 25 adds PostgreSQL-only [artifact registry, revision-specific review and explicit revision requests](backend-artifacts.md). Legacy hash-only review remains valid for the first revision, not for later revisions.
