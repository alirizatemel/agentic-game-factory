# Project events, snapshots and SSE (Phase 3 / Step 24)

Migration `0005_project_events.sql` introduces `project_event_streams` and
`project_events`. All changes use the existing PostgreSQL transaction:
database triggers append events for project, agent, task, job state, worker
attempt and artifact changes. Rollback removes both the change and its event.
Each project has its own contiguous sequence; the stream row serializes
writers to that project. Existing projects receive one baseline event, not
invented historical transitions. Standalone Foundation jobs are excluded.
The durable audit log remains separate and is not pruned by this feature.

The project retains its latest 2,048 events; older events are pruned in the
same transaction. This bounded outbox is a read-side delivery log, not an
external message broker or a complete immutable audit history.

## HTTP contract

All routes are PostgreSQL-only, under `/api/v1/projects/{project}`.

| GET route | Purpose |
| --- | --- |
| `/snapshot` | Consistent project, agent, task, dependency, artifact digest and active attempt projection with cursor and database time |
| `/events?after=0&limit=128` | Ordered JSON event page strictly after the cursor |
| `/events/stream?after=0&limit=128&follow=true` | SSE replay, then live polling |

Cursor values are nonnegative canonical decimal **strings** (signed 64-bit
range); do not convert them to JavaScript Number. Use BigInt for comparisons
or increment operations. The snapshot is read in one repeatable-read
transaction and its cursor includes every visible change. It does not expose
raw task prompts, role descriptions, worker identity, review notes, credentials
or artifact contents. IDs, validated keys/capabilities, timestamps, status and
artifact digests remain visible. Existing director routes have their original
contracts.

Events carry schema_version 1, project key, sequence, kind, timestamp,
applicable entity IDs and allowlisted payload. Kinds:
`project.baseline`, `project.created`, `project.paused`, `project.resumed`,
`agent.registered`, `task.registered`, `task.state_changed`,
`attempt.claimed`, `attempt.renewed`, `attempt.closed`, `artifact.created`.
They are invalidation notifications, not exhaustive JSON state patches.
A transaction can emit several events, including intermediate state changes;
refresh the snapshot for authoritative final state. Dependency edges are
registered atomically with the plan, not individually published. Passive retry
cooldown expiration is time-derived from snapshot time and retry timestamp;
lease expiry requires the existing explicit reconcile workflow.

## Consumer and recovery rules

1. Fetch snapshot and remember its cursor. Read only events after that cursor.
2. JSON pages return `events`, `cursor`, `high_watermark`, `retained_through`
   and `has_more`; page size is 1–128. Continue until caught up.
3. SSE frames use `event: project_event`, `id: <seq>` and JSON `data:`. Use
   a named event listener, not only EventSource.onmessage. On reconnect the
   HTTP Last-Event-ID header overrides the query cursor. Deduplicate sequence
   IDs already processed; if a sequence is missing, refresh the snapshot.
4. Invalid cursor syntax returns a validation error. A cursor outside the
   retained range (including future cursors), or a detected missing event,
   returns HTTP 409 with `event_cursor_reset` before SSE begins. If the gap
   occurs after headers, the server emits `event: reset` without an ID and
   closes. Close the client stream, fetch a fresh snapshot, and reconnect at
   its cursor. A storage interruption emits reset with reason
   `storage_unavailable`; retry with backoff. On an EventSource error that
   prevents reading the HTTP status, use a fresh snapshot to recover.
5. Each SSE connection polls every 0.5 seconds when idle, sends idle heartbeat
   comments every 10 seconds, and ends normally after about 30 seconds.
   EventSource can reconnect normally using its last received ID.
   `follow=false` sends exactly one page and closes; use JSON pagination or
   a new request if more events remain. No connection or read transaction is
   held between pages. No asynchronous broker or background dispatcher.

The local API has no authentication yet. Keep it on loopback only; do not
expose it through a proxy or tunnel. No frontend integration, paid service,
GitHub Actions, or real worker execution is part of this step.

## Windows acceptance

Use the existing application and explicit test DSNs per
[PostgreSQL setup](backend-postgres.md). Back up real data before migration.
From repository root:

```powershell
git pull origin main
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-api.txt
& $py -m game_factory.migrate
& $py -m game_factory.migrate
& $py -m game_factory.migrate --check
& $py -m unittest discover -s tests -v
```

With Step 25, expected from v5: [6], repeat [], check version 6; from scratch: [1,2,3,4,5,6].
Run the full suite without skips. See [artifact registry](backend-artifacts.md) for new event kinds and the snapshot revision ID. Tests isolate their own random PostgreSQL
schemas, including rollback, concurrent snapshot/order, retention, migration,
redaction and replay checks.

For a real HTTP smoke, create a fresh demonstration project with a unique key:

```powershell
$p = Get-Content examples/project-mansion-plan.json -Raw | ConvertFrom-Json
$p.key = 'events-' + [guid]::NewGuid().ToString('N')
$file = Join-Path ([System.IO.Path]::GetTempPath()) "$($p.key).json"
$p | ConvertTo-Json -Depth 20 | Set-Content -Encoding utf8 $file
& $py -m game_factory.orchestration apply $file
Remove-Item $file
$p.key
& $py -m game_factory.api --storage postgres
```

In a second shell, substitute that printed key:

```powershell
$key = 'YOUR-TEST-PROJECT-KEY'
$base = "http://127.0.0.1:8000/api/v1/projects/$key"
$snapshot = Invoke-RestMethod "$base/snapshot"
$cursor = $snapshot.cursor
curl.exe -N "$base/events/stream?after=$cursor"
```

In a third shell set the same base URL and POST pause:

```powershell
Invoke-RestMethod -Method Post "$base/pause" -ContentType "application/json" -Body '{}'
```

Verify `project.paused` arrives with the next sequence. Record its ID, stop
curl with Ctrl+C, then POST `$base/resume` with the same empty JSON body while disconnected. In the second
shell set `$last` to the recorded ID and reconnect:

```powershell
curl.exe -N -H "Last-Event-ID: $last" "$base/events/stream?after=$cursor&follow=false"
Invoke-RestMethod "$base/events?after=$last"
Invoke-RestMethod "$base/snapshot"
```

Only the missed resume event should replay; JSON and snapshot cursors should
agree and paused must be false. Do not force retention gaps in the application
database; the integration tests cover them in isolated schemas.
