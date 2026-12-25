# Artifact registry, review and revision lineage (Phase 3 / Step 25)

Migration 0006 adds immutable `artifact_revisions`, `artifact_reviews` and
`artifact_revision_requests`. Existing `artifacts` remains the current
candidate projection and existing `audit` remains the workflow log. Each
revision preserves the exact UTF-8 canonical JSON, SHA-256 digest, revision
number, parent revision ID, generation attempt number and optional worker
attempt ID. A database constraint checks the digest against the stored bytes;
history rows cannot be updated or deleted by normal SQL DML. Review receipts
and revision requests retain immutable copies of notes and timestamps.
No artifact, audit, job or worker receipt is discarded during upgrade. Existing
artifacts are marked legacy, and creation time and worker attempt link are
recovered only from existing evidence. Old events are not rewritten or replayed.

Only the deterministic mock JSON provider is supported. This is not file
storage, a binary upload service, a real model integration or an authenticated
reviewer identity system.

## State and safety rules

- Generation creates a new immutable revision and current candidate atomically.
  Worker generation links to its fenced attempt; direct mock generation
  records the generation attempt number without inventing a worker identity.
- Review binds a revision ID AND exact digest. Approval permits the existing
  completion command; dependent tasks remain blocked until completion.
- Reject remains terminal unless the director explicitly requests another
  revision of that current rejected artifact. The request and note are stored;
  the current pointer is removed, job returns to queued, and the historical
  artifact remains accessible.
- Keep the original lifetime limit of three generation attempts. No reset of
  counters/fences or automatic revision. Retry failures and revision generation
  share the same budget. No revision after approve, complete, fail or cancel.
  Paused projects still cannot dispatch.
- Mock generation does not interpret revision feedback; identical bytes are
  possible. Distinct revision IDs remain mandatory. The legacy hash-only
  review command/API works for first revisions only; use the revision-specific
  endpoint for subsequent revisions. Old accepted worker results are receipts
  only, never writes to a new revision.
- Exact repeat of a revision-specific review or revision request (same ID,
  digest, decision/note) returns a replay receipt without changing state.
  A conflicting decision, digest or note is rejected. An old reject replay
  never approves a new revision. All operations use the existing writer lock.
- SQLite retains its original behavior without registry routes, revision
  requests or new schema. No public deployment; keep API on loopback only.

## HTTP contract

All new routes require PostgreSQL; base `/api/v1/jobs/{job_id}/artifacts`.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | base | Ordered metadata for up to three generated revisions |
| GET | base/`{revision_id}` | Metadata and exact canonical JSON content string, digest verified |
| POST | base/`{revision_id}/review` | `{decision, sha256, note}` |
| POST | base/`{revision_id}/revise` | `{sha256, note}`, explicit rejected revision request |

IDs are scoped to the job; wrong job/revision returns 404. Invalid body
returns 422; invalid transition/digest or conflicting replay returns 409.
Review and revision receipts describe the original command only, not the
current job state. GET job or history to retrieve current state. History
metadata excludes notes and content; exact content is available only from
the dedicated detail route. Existing director job show still includes its
current artifact and audit notes. Authentication is deferred to Step 27.

Project snapshots include `artifact_revision_id` alongside the current
digest (both null when no candidate exists). New `artifact.reviewed` and
`artifact.revision_requested` events and extended `artifact.created`
payloads contain safe IDs, digest and decision only, not raw text/notes.
Older retained events may not contain revision IDs: use a fresh snapshot.
Events remain invalidation notifications, not complete state patches.

## Windows acceptance

From the repository root using existing application/test DSNs and venv:
```powershell
git pull origin main
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-api.txt
& $py -m game_factory.migrate
& $py -m game_factory.migrate
& $py -m game_factory.migrate --check
& $py -m unittest discover -s tests -v
```

Expected v5 -> [6], repeat [], check version 6; fresh [1,2,3,4,5,6].
The integration suite uses isolated random schemas. Back up real data
before migrating. Verify legacy artifacts, reviews, worker receipts, and
audit records survive byte-for-byte; no fabricated old events.

For a real HTTP smoke, start the local API with
`& $py -m game_factory.api --storage postgres`. In another PowerShell:
```powershell
$base = "http://127.0.0.1:8000/api/v1/jobs"
function Post-Agf($url, $body) {
    Invoke-RestMethod -Method Post -Uri $url -ContentType "application/json" -Body ($body | ConvertTo-Json)
}
$j = Post-Agf $base @{key=("artifact-smoke-"+[guid]::NewGuid().ToString("N"));brief="Mock artifact review"}
$root = "$base/$($j.id)"
Post-Agf "$root/run" @{}
$r1 = (Invoke-RestMethod "$root/artifacts").revisions[0]
Post-Agf "$root/artifacts/$($r1.id)/review" @{decision="reject";sha256=$r1.sha256;note="Needs revision"}
Post-Agf "$root/artifacts/$($r1.id)/revise" @{sha256=$r1.sha256;note="Try again"}
Post-Agf "$root/run" @{}
$history = Invoke-RestMethod "$root/artifacts"
$r2 = $history.revisions[1]
$history
Post-Agf "$root/artifacts/$($r2.id)/review" @{decision="approve";sha256=$r2.sha256;note="Accepted"}
Post-Agf "$root/run" @{}
Invoke-RestMethod "$root/artifacts/$($r1.id)"
```

Verify two revisions with distinct IDs, parent linkage and preserved rejection
and approval decisions. The deterministic mock can have the same digest in both
revisions. Repeat the old rejected review (same note) and confirm replay does
not change the new job. A conflicting old approve or hash-only legacy approve
must return 409. Do not change real project data for acceptance.
