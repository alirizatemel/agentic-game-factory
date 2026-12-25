# Worker claim, lease and fencing (Phase 3 / Step 22)

Step 22 adds a PostgreSQL-only, loopback-only mock worker coordination API.
Step 23 adds [lifecycle controls](backend-lifecycle.md): retry cooldown,
absolute timeout, cancellation and pause/resume. The Step 22 rules below
remain in force except for the documented lifecycle extensions.
It does not introduce provider calls, autonomous polling, public access,
authentication, or parallel remote execution. SQLite's legacy Foundation
workflow remains available. The API routes exist in SQLite mode but reject
worker operations (409) without creating a SQLite database.

## Durable state and rules

Migration `0003_worker_leases.sql` adds `worker_attempts` and permits the
`leased` job status. Existing v1/v2 data and migrations are preserved.
The attempt has a unique identity, job ID, worker key, claim key, claim/expiry
times, duration, fencing token and terminal receipt. The per-job fencing
token is the monotonically increasing attempt counter (including earlier
manual attempts). A partial unique index permits at most one active attempt
per job; uniqueness additionally protects (job, fence) and (worker, claim key).

- Claim is transactional: after acquiring the same database-scoped writer lock
  used by the Foundation, validate project/agent, reconcile expired attempts
  in that project/agent, select the first ready assigned task in deterministic
  task-key order, consume one bounded attempt, insert a lease and mark the job
  leased in one commit. Only tasks whose dependencies are complete qualify.
  No standalone job is claimed. Multiple local workers may request a task,
  but at most one claim can own that task. Capabilities are still metadata.
- A matching replay of a successful claim (same worker key, claim key,
  project, agent, duration) returns the still-live lease without a new attempt.
  A changed request or closed/expired replay conflicts. A no-work response
  has no lease and consumes no key/attempt; it may be polled later with the
  same key. Choose a new claim key for a new attempt.
- Lease duration is 1–300 seconds, default 60. Expiry and renewal use
  PostgreSQL `clock_timestamp()` after taking the lock. Heartbeat requires
  exact attempt ID, worker and fence, while still active and unexpired. It
  extends from DB time, not cumulatively from the old deadline.
- A new claim for the same project/agent reconciles expired leases. Each expiry
  consumes the already recorded attempt; after the third attempt the job
  fails instead of being reclaimed. An expired lease is immediately rejected
  for heartbeat/result, but remains displayed as leased until reconciliation.
  There is no background reaper. Step 23 adds explicit reconciliation and a
  2/4-second cooldown before reclaim.
- Result submission checks exact identity, fence and expiry, and validates
  the outcome/digest against the deterministic mock fixture. The worker runs
  the mock outside the database transaction; the server independently
  regenerates only the bounded fixture to verify the digest. Arbitrary output,
  real providers, and real provider retries are not supported.
- Result, artifact, job status, audit and terminal attempt receipt commit
  atomically. Success enters `awaiting_review`, not complete. Failure
  follows the existing bounded mock retry rule. An identical accepted result
  replays the original receipt, even if the job has subsequently advanced;
  it does not mutate current state. A different result, wrong worker/fence or
  expired unaccepted attempt returns 409. No stale worker may renew or
  overwrite the accepted artifact.
- Manual Foundation CLI/API run is rejected while the job is leased; after
  expired lease reconciliation a queued job may again use the manual mock path.
  Existing approved -> complete and hash-bound review remain intact.

This guarantees exclusive **database** ownership and idempotent accepted
results. It does not guarantee exactly-once external side effects. Worker
keys are self-declared identifiers, not credentials. The shared advisory lock
is a deliberately coarse local prototype lock, not scalable production dispatch.
Do not expose the API via public host, tunnel or reverse proxy; authentication
is deferred to Step 27.

## HTTP contracts

All mutations require application/json. Existing job routes retain their
behavior (the status enum now includes leased). The OpenAPI snapshot includes
the three new local worker routes:

| POST | Body | Result |
|---|---|---|
| `/api/v1/workers/claim` | project, agent, worker, claim_key, lease_seconds | lease or null |
| `/api/v1/attempts/{id}/heartbeat` | worker, fence | renewed lease |
| `/api/v1/attempts/{id}/result` | worker, fence, outcome, sha256 | stable receipt |

Outcome is success (requires lowercase SHA-256) or retryable_failure (null
SHA-256). A lease exposes the attempt ID, fence, expiry, brief, fixture and
assigned project/task/agent. Receipt includes accepted status, digest and a
replayed flag. HTTP errors use the existing sanitized envelope.

## Windows acceptance

Set both existing DSNs as in [PostgreSQL setup](backend-postgres.md).
From the repository root:

```powershell
git pull origin main
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m game_factory.migrate
.\.venv\Scripts\python.exe -m game_factory.migrate
.\.venv\Scripts\python.exe -m game_factory.migrate --check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Step 22 applied [3] to v2. With Step 25, current migration version is 6
(fresh [1, 2, 3, 4, 5, 6], existing v5 [6], second apply []). Full suite requires explicit test DSN; tests create
random test schemas and inject expiry only in those schemas.
Never manipulate lease rows in an application database for testing.

### One-shot mock worker

The example plan from Step 21 may have completed. Create a fresh local demo
plan with a distinct project key (without editing the committed file):

```powershell
$py = ".\.venv\Scripts\python.exe"
$plan = Get-Content examples/project-mansion-plan.json -Raw | ConvertFrom-Json
$plan.key = 'lease-' + [guid]::NewGuid().ToString('N')
$path = Join-Path ([System.IO.Path]::GetTempPath()) "$($plan.key).json"
$plan | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 $path
$project = & $py -m game_factory.orchestration apply $path | ConvertFrom-Json
$project.key
& $py -m game_factory.api --storage postgres
```

In another terminal set the project key to the printed value:

```powershell
$py = ".\.venv\Scripts\python.exe"
$projectKey = "REPLACE_WITH_DEMO_KEY"
& $py -m game_factory.workers $projectKey designer worker-a claim-a --lease-seconds 60
```

This explicit one-shot process uses only fixed loopback HTTP, computes the
mock digest outside the API transaction, and submits it. Expect a receipt
with status awaiting_review. No automatic retry or polling. Inspect the
job via the existing API; then manually approve its real digest and complete
the job as described in [project DAG](backend-orchestration.md).
Use unique claim keys per worker for later work. The CLI does not automatically
resubmit an ambiguous failed transport call; inspect the job and use the
result endpoint with the original attempt/fence/outcome/digest to retrieve
the stored receipt if needed.

### Expiry and fencing (fresh project, before sending a result)

With the API running and a queued ready task assigned to designer:

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$old = (Invoke-RestMethod -Method Post -Uri "$base/workers/claim" -ContentType 'application/json' -Body (@{project=$projectKey;agent='designer';worker='worker-old';claim_key='claim-expiring';lease_seconds=1} | ConvertTo-Json)).lease
Start-Sleep -Seconds 2
# First claim after expiry reconciles it and returns no work during the cooldown.
Invoke-RestMethod -Method Post -Uri "$base/projects/$projectKey/reconcile" -ContentType 'application/json' -Body '{}'
Start-Sleep -Seconds 3
$new = (Invoke-RestMethod -Method Post -Uri "$base/workers/claim" -ContentType 'application/json' -Body (@{project=$projectKey;agent='designer';worker='worker-new';claim_key='claim-replacement';lease_seconds=60} | ConvertTo-Json)).lease
$old
$new
# Must return 409; this is the expired worker.
Invoke-RestMethod -Method Post -Uri "$base/attempts/$($old.attempt_id)/heartbeat" -ContentType 'application/json' -Body (@{worker=$old.worker;fence=$old.fence} | ConvertTo-Json)
```

The replacement has the same job ID but a new attempt ID and higher fence.
The old worker's result is also rejected even if its digest is correct.
The integrated PostgreSQL tests verify both, concurrent claims/results,
rollback, expiry budget and human review. A manual run while leased
returns 409. To finish the replacement mock, use the one-shot worker command
with the same worker-new/claim-replacement/60 parameters while its lease is live.
Do not run the one-shot and expiry scenarios against the same already-processed
demo plan.

