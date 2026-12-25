# PostgreSQL Foundation storage (Phase 3 / Step 20)

PostgreSQL is an explicit opt-in alternative to the existing SQLite
repository. Both the CLI and local FastAPI control plane use the same domain,
mock provider and review-by-digest workflow. No API contract changes, paid
services, remote workers, or SQLite data import are included.

## Local Windows setup

Use a local PostgreSQL 17 installation (or Docker Desktop if already installed).
With an existing PostgreSQL installation, create a dedicated UTF-8 database
`agf`, a disposable test database `agf_test`, and a non-superuser login
`agf` that owns them. Choose your own password, not a production account.

Alternatively, for a new local development container, PowerShell:

```powershell
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
docker run -d --name agf-postgres -p 127.0.0.1:5433:5432 -e POSTGRES_USER=agf -e POSTGRES_PASSWORD -e POSTGRES_DB=agf -v agf-postgres-data:/var/lib/postgresql/data postgres:17
docker exec agf-postgres pg_isready -U agf -d agf
```

Wait for PostgreSQL to accept connections, then create the separate test database:

```powershell
docker exec agf-postgres createdb -U agf agf_test
$env:AGF_POSTGRES_DSN = "postgresql://agf:$($env:POSTGRES_PASSWORD)@127.0.0.1:5433/agf"
$env:AGF_TEST_POSTGRES_DSN = "postgresql://agf:$($env:POSTGRES_PASSWORD)@127.0.0.1:5433/agf_test"
```

For an existing local database substitute your actual port, database, username
and password (URL-encode any URI-reserved password characters, or use libpq
keyword/value DSN format). Keep the password in a secure local place; do not
commit it or paste the DSN into issues. Environment variables are scoped to
the PowerShell session. On subsequent Docker sessions use `docker start
agf-postgres` and set the DSNs using the original password; changing the
environment variable does not change the initialized database password.
The example Docker bootstrap user is privileged inside its isolated local
container; do not reuse this setup in production.

From the repository root, use the existing Python virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m game_factory.migrate --check
.\.venv\Scripts\python.exe -m game_factory.migrate
.\.venv\Scripts\python.exe -m game_factory.migrate
.\.venv\Scripts\python.exe -m game_factory.migrate --check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On a new DB the first check **intentionally fails** without creating a schema.
Step 20 originally applied migration 1. With Step 25 a fresh database
applies `[1, 2, 3, 4, 5, 6]`; an existing v5 database applies `[6]`. The second apply
returns `newly_applied: []`, and final check returns `current_version: 6`.
See [project DAG](backend-orchestration.md), [worker leases](backend-workers.md),
[lifecycle controls](backend-lifecycle.md), [project events](backend-events.md) and [artifact registry](backend-artifacts.md).
The PostgreSQL integration tests require `AGF_TEST_POSTGRES_DSN`; without it
they explicitly skip. They create/tear down random test-only schemas,
never the application schema. No extra database is created by the test suite.

## Use PostgreSQL

```powershell
$key = 'step20-' + [guid]::NewGuid().ToString('N')
$job = .\.venv\Scripts\python.exe -m game_factory --storage postgres submit --key $key --brief "Draft an entrance hall" | ConvertFrom-Json
.\.venv\Scripts\python.exe -m game_factory --storage postgres run $job.id
.\.venv\Scripts\python.exe -m game_factory --storage postgres show $job.id
.\.venv\Scripts\python.exe -m game_factory.api --storage postgres
```

Inspect the same job from http://127.0.0.1:8000/docs or use
`GET /api/v1/jobs/{id}`. Review with the actual SHA-256 and run to completion
as in Step 19. Restart the server and verify the same job, artifact, review,
and audit history. Stop the server with Ctrl+C; stop the optional container
with `docker stop agf-postgres` (the named volume remains).

SQLite remains the default when `--storage` is absent. The previous
`--db` syntax and data are unchanged. PostgreSQL rejects `--db`, requires
the DSN, and never falls back to SQLite. The health endpoint is liveness,
not database readiness; job storage failures return a sanitized 503.

## Persistence and migration rules

- The `agf` schema contains `jobs`, `artifacts`, `audit` and
  `schema_migrations`. Migration SQL is in `game_factory/migrations`,
  ordered by consecutive version. The ledger keeps name, normalized SHA-256,
  and application timestamp. Never edit an applied migration; add a new file.
- Explicit migration uses a transaction-scoped advisory lock shared with
  writes. Pending schema changes and ledger writes commit together; failure
  rolls back. A missing, older, newer or checksum-mismatched ledger stops
  application access. Checks validate migration history, not all possible
  manual schema alterations. Back up real data before future migrations.
- Job state, canonical UTF-8 payload/digest, and audit events commit atomically.
  Unique request keys and artifact primary keys enforce replay invariants.
  Writers serialize through one coarse database-scoped advisory lock; reads
  use a repeatable read-only snapshot. Sequence gaps after rollback are normal.
  This is not a scalable lease/worker implementation; Steps 21–22 address that.
- No automatic SQLite-to-PostgreSQL import. Keep existing SQLite files intact.
  Use PostgreSQL for new mock jobs. Connections close per operation; no pool,
  public hosting or authentication is introduced at this stage.
