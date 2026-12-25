# Retry, timeout, cancellation and pause/resume (Phase 3 / Step 23)

Migration `0004_task_lifecycle.sql` adds project pause state, project control
audit, a durable job retry timestamp, canceled job state, and absolute worker
attempt deadlines plus canceled/timed-out attempt states. Existing plans,
digests, artifacts, audit, attempts and terminal receipts are preserved.
An old lease retains at least its pre-migration expiry horizon; new claims use
the fixed requested absolute timeout. Historical migration files remain immutable.

## Runtime rules

- The existing maximum of three total generation attempts is shared between
  manual mock and worker paths. For **project-linked PostgreSQL tasks**, a
  retryable mock failure, expired lease or timed-out attempt schedules a
  durable cooldown: 2 seconds after attempt 1, 4 seconds after attempt 2.
  After attempt 3 the job fails; no fourth attempt. Scheduling uses DB time
  at failure/reconciliation. Existing standalone Foundation (including SQLite)
  jobs still retry immediately. This is intentionally a small fixed mock
  policy, not a real-provider backoff or budget policy.
- A queued task in cooldown remains queued but is not ready. Project show
  exposes `retry_not_before` and `retry_waiting`. Both claim and manual run
  respect cooldown; retry checks consume no attempt or artifact. The expired
  attempt is reconciled only once, so repeated polls never reset cooldown.
- Absolute attempt timeout: claim accepts `timeout_seconds` between 1 and 3600
  (default 300), distinct from lease seconds. The server sets `deadline_at`
  once; initial expiry and all heartbeat renewals are capped at this deadline.
  An attempt whose limiting expiry is the deadline is timed out; a lease that
  lapsed earlier is expired even if reconciliation runs late. No heartbeat or
  result can be accepted after the limiting expiry. A new attempt requires a
  new claim key and higher fence.
- **Pause** is a project dispatch barrier. New claims return no work; manual
  generation returns 409; ready queries return no tasks. In-flight leases
  may heartbeat and submit results, and review/completion of existing outputs
  remains available. Cancellation and expiry reconciliation are allowed
  while paused. Resume releases only otherwise eligible work, respecting DAG
  and cooldown. Repeated pause/resume on same state is a no-op; transitions
  persist one audit record. This is a safe boundary, not process suspension.
- **Cancel** is a terminal director operation for project-linked jobs in
  queued, leased, awaiting-review or approved state. A required note
  is persisted in job audit. A leased attempt is closed and its fence revoked
  in the same transaction. Queued cooldown is cleared. Existing artifacts and
  review audit are retained but no later run/approval can complete canceled
  work. Downstream nodes stay blocked. Completed, failed and rejected
  jobs cannot be canceled. Repeated cancellation returns unchanged state,
  preserving the original note. An identical previously accepted result
  may still replay its immutable receipt without changing canceled state.
- Reconciliation happens during claims (project/agent scope) or explicitly
  for all agents in a specified project, including paused projects. No
  periodic background runner, OS process termination, provider invocation
  or automatic remote worker is introduced. A running external process would
  need cooperative stopping/checkpoints and later integration; fencing
  guarantees no stale database result, not external cancellation.

Project controls, claim, reconciliation, manual run, cancellation and result
use the existing shared PostgreSQL write lock. All state and audit changes
commit or roll back together. An attempt that finishes just before cancel
may leave an accepted artifact preserved for audit; cancel never rewrites it.
The local API is still unauthenticated. Do not expose it publicly.

## API additions

All use JSON and the PostgreSQL storage mode. Standalone SQLite rejects these
controls with HTTP 409; its job API remains unchanged in behavior.

| POST endpoint | Body | Result |
|---|---|---|
| `/api/v1/projects/{project}/pause` | `{}` | project, paused, changed |
| `/api/v1/projects/{project}/resume` | `{}` | project, paused, changed |
| `/api/v1/projects/{project}/reconcile` | `{}` | project, expired, timed_out counts |
| `/api/v1/jobs/{job_id}/cancel` | `{"note":"stop"}` | id, canceled status, changed |

The existing worker claim accepts the optional `timeout_seconds` field;
same claim key replay requires the same timeout as well as the original
parameters. Lease views now include `deadline_at`. The one-shot mock worker
CLI also accepts `--timeout-seconds`. The OpenAPI snapshot is updated.

## Local Windows acceptance

Use the existing application/test DSNs from [PostgreSQL setup](backend-postgres.md).
From the repository root:

```powershell
git pull origin main
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-api.txt
& $py -m game_factory.migrate
& $py -m game_factory.migrate
& $py -m game_factory.migrate --check
& $py -m unittest discover -s tests -v
```

Step 23 applied [4] to v3. With Step 25, existing v5 DB applies [6], fresh DB
[1,2,3,4,5,6], second apply [] and check version 6. See [artifact registry](backend-artifacts.md). Full suite needs the explicit test DSN; the suite owns
random schemas and adjusts clock-related fields only in test schemas.

### Actual timeout, retry and cancellation smoke

Open a local PostgreSQL-backed API (one shell). In a second shell with the
same DSN setup, register a fresh demonstration plan:

```powershell
$py = ".\.venv\Scripts\python.exe"
$p = Get-Content examples/project-mansion-plan.json -Raw | ConvertFrom-Json
$p.key = 'lifecycle-' + [guid]::NewGuid().ToString('N')
$file = Join-Path ([System.IO.Path]::GetTempPath()) "$($p.key).json"
$p | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 $file
$project = & $py -m game_factory.orchestration apply $file | ConvertFrom-Json
$key = $project.key
$base = 'http://127.0.0.1:8000/api/v1'
function Post-Agf($route, $body) {
    Invoke-RestMethod -Method Post -Uri "$base/$route" -ContentType 'application/json' -Body ($body | ConvertTo-Json)
}
Post-Agf "projects/$key/pause" @{}
Post-Agf "workers/claim" @{project=$key;agent='designer';worker='worker-a';claim_key=$key;lease_seconds=60;timeout_seconds=1}
Post-Agf "projects/$key/resume" @{}
$first = (Post-Agf "workers/claim" @{project=$key;agent='designer';worker='worker-a';claim_key=$key;lease_seconds=60;timeout_seconds=1}).lease
Start-Sleep -Seconds 2
Post-Agf "projects/$key/reconcile" @{}
& $py -m game_factory.orchestration show $key
```

The pause claim yields null; the resume claim acquires fence 1 with expiry
equal to deadline. Reconciliation reports timed_out:1, then repeated
reconciliation reports zero. The task is queued with cooldown. After the
2-second wait, acquire a new claim (the previous claim key is closed):

```powershell
Start-Sleep -Seconds 3
$second = (Post-Agf "workers/claim" @{project=$key;agent='designer';worker='worker-b';claim_key=$key;lease_seconds=60;timeout_seconds=300}).lease
Post-Agf "jobs/$($second.job_id)/cancel" @{note='QA cancellation demonstration'}
Post-Agf "jobs/$($second.job_id)/cancel" @{note='Duplicate request'}
& $py -m game_factory.orchestration ready $key
# Expect HTTP 409, revoked worker:
Post-Agf "attempts/$($second.attempt_id)/heartbeat" @{worker=$second.worker;fence=$second.fence}
```

Expected: second fence 2, cancellation changed true then false, no ready
descendants, and rejected heartbeat/result. Use Swagger/OpenAPI and the
test suite for identical-result replay, cancellation-vs-result races and
manual-run gates. No actual production jobs or paid providers are involved.
