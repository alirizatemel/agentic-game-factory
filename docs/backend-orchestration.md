# Project, agent and dependency DAG (Phase 3 / Step 21)

PostgreSQL is authoritative for project plans. The original SQLite Foundation
CLI/API remains standalone and unchanged in behavior. No agents execute
autonomously: this is the planning and dependency gate, not a worker runtime.

## Schema v2 and workflow

Migration `0002_project_dag.sql` adds four tables without editing migration
0001 or rewriting existing jobs/artifacts/audit:

- `projects`: unique key, display name, canonical plan SHA-256.
- `agents`: project-scoped role and declared capabilities (metadata only).
- `tasks`: project-scoped task key, assigned agent, unique Foundation job ID.
- `task_dependencies`: task → prerequisite, same-project composite foreign
  keys, uniqueness and no self-edge.

A task's state is the state of its linked Foundation job; no second status
field. PostgreSQL planning and Foundation mutations use the same transaction
lock. Plan registration creates all records and jobs or rolls back together.
Reapplying the same canonical plan returns the original IDs, including any
job progress; changing the plan for an existing project key conflicts.
No project edit/delete, runtime registration, task leases, dispatch or artifact
handoff is implemented at this step. Adding/revising a workflow is a later
model decision; for experiments, use a new project key.

Graph validation rejects missing agents/tasks, duplicate keys/edges, self
dependencies and cycles (including disconnected cycles). Kahn's topological
sort is deterministic, non-recursive and bounded. The JSON plan accepts
1–64 agents, 1–512 tasks, up to 64 prerequisites per task, up to 32 capability
keys per agent, and a 4 MiB file limit. Keys are lowercase ASCII identifiers
starting with a letter; agent/role/capabilities are not permissions.

A ready task is queued with **every** direct prerequisite complete, irrespective
of declaration order. Awaiting review, approved (before completion), failed
and rejected prerequisites do not release children. Readiness is a snapshot,
not a claim. The existing Foundation CLI and HTTP run endpoint enforce the
same dependency gate during a write transaction, before any attempts or
artifacts are created; blocked execution is a workflow conflict (HTTP 409).
Independent ready tasks may be listed together, but no actual parallel
workers are launched. Standalone jobs have no prerequisites.

## Local acceptance (Windows PowerShell)

From the project root, after setting the existing `AGF_POSTGRES_DSN` and
`AGF_TEST_POSTGRES_DSN` as documented in [PostgreSQL setup](backend-postgres.md):

```powershell
git pull origin main
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m game_factory.migrate
.\.venv\Scripts\python.exe -m game_factory.migrate
.\.venv\Scripts\python.exe -m game_factory.migrate --check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

At Step 21 a v1 database applied `[2]`. With Step 23, see
[lifecycle controls](backend-lifecycle.md) for migration version 4 and
[worker leases](backend-workers.md) for explicit local worker commands. All PostgreSQL tests
use random test schemas under the explicit test DSN. Never point the test DSN
at production. Install the optional dependencies and set both DSNs for the
full suite; without a test DSN the real database tests skip explicitly.

## Try a diamond DAG

```mermaid
flowchart TD
    A["design-brief (Designer)"] --> B["implement-hall (Developer)"]
    A --> C["mock-props (Environment)"]
    B --> D["qa-pass (QA)"]
    C --> D
```

```powershell
$py = ".\.venv\Scripts\python.exe"
$project = & $py -m game_factory.orchestration apply examples/project-mansion-plan.json | ConvertFrom-Json
& $py -m game_factory.orchestration show mansion-demo
& $py -m game_factory.orchestration ready mansion-demo
& $py -m game_factory.orchestration ready mansion-demo --agent qa
```

On first registration only `design-brief` is ready. If the project key was
already registered, inspect its current state; a replay preserves progress.
Try running the QA task directly before prerequisites are complete:

```powershell
$qaId = ($project.tasks | Where-Object key -eq 'qa-pass').job_id
& $py -m game_factory --storage postgres run $qaId
```

Expect exit code 2 and a dependency conflict; zero attempts and no artifact
have been created. The same direct HTTP run request returns 409.

Run the design task manually through the existing mock lifecycle:

```powershell
$designId = ($project.tasks | Where-Object key -eq 'design-brief').job_id
& $py -m game_factory --storage postgres run $designId
$view = & $py -m game_factory --storage postgres show $designId | ConvertFrom-Json
$view.artifact
```

Only after reviewing the artifact, approve it with its actual SHA-256:

```powershell
& $py -m game_factory --storage postgres review $designId approve --sha256 $view.artifact.sha256 --note "Reviewed local mock design"
& $py -m game_factory.orchestration ready mansion-demo
& $py -m game_factory --storage postgres run $designId
& $py -m game_factory.orchestration ready mansion-demo
```

Approval alone leaves the dependent tasks blocked. Completing the approved
design releases both `implement-hall` and `mock-props`; QA becomes ready only
after both complete. Use their job IDs with the same manual commands. A
rejected/failed prerequisite leaves its downstream work blocked. The local
API can inspect/run/review these job IDs; Step 21 adds no project HTTP routes
or project UI yet. The existing OpenAPI contract remains unchanged.

Do not deploy the unauthenticated local prototype publicly. Step 22 adds [worker claim, lease expiry and fencing](backend-workers.md);
Step 23 adds [retry, timeout, cancellation and pause/resume](backend-lifecycle.md).
Event streaming remains a later step.
