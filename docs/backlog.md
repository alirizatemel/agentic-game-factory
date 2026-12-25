# GitHub backlog seed

The current phase sequence and approval gates are described in [target architecture](architecture-target.md). Local tests replace GitHub Actions.

Use one issue and small, reversible commits per approved step. Routine
factory development goes directly to main; use a branch and reviewed PR for
large or risky changes. The owner accepts each step before the next begins.
The architecture document gives each milestone's completion criteria.

- **Milestone 0 / Foundation:** Bootstrap the project and ship a zero-cost
  orchestration slice. Accept when separate CLI invocations can submit,
  produce a single artifact, enforce review by hash, and resume to completion;
  retry exhaustion and duplicate replay are tested.
- **Milestone 1 / Core Orchestration:** Add a dependency graph and validate
  missing/cyclic edges; add a worker lease contract and test expired and
  duplicate completions before introducing remote workers.
- **Milestone 2 / Human-in-the-loop:** Add authenticated review, revision
  lineage, and a charge reservation ledger; fail closed with no limits.
- **Milestone 3 / Asset Production:** Add artifact storage and registry,
  then validate a no-cost fixture through a Blender worker.
- **Milestone 4 / Game Engine Integration:** Verify Unreal editor automation
  and a separately packaged Windows build through a controlled worker.
- **Milestone 5 / Control Center:** Surface jobs, artifacts, review, logs and
  recorded spend after the backend contracts are stable.
- **Milestone 6 / Project Mansion Prototype:** Review an original playable
  Windows reference build produced by the pipeline.

## Phase 2 — Frontend (owner approved 2026-12-25)

- Step 12 — Camera, zoom and pan.
- Step 13 — Offices, doors and interactions.
- Step 14 — Agent characters and animations. **Owner approved.**
- Step 15 — Time-based dynamic lighting. **Owner approved.**
- Step 16 — Weather and window effects. **Owner approved.**
- Step 17 — Success, production and risk effects. **Owner approved.**

Each step needs explicit owner acceptance before starting the next.

## Phase 3 — Backend and orchestration (Steps 18–28)

The following is the working sequence for the already-approved architecture;
Steps 18–23 are implemented. Later scopes are reviewed one at a time.

| Step | Scope | Acceptance gate |
| --- | --- | --- |
| 18 | Extract Foundation domain, application, repository and CLI boundaries | Existing CLI and database compatibility; domain, rollback and mock-only tests — **Owner approved** |
| 19 | FastAPI control-plane skeleton and typed contracts | Local-only health/API contracts and validation; no public deployment — **Owner approved** |
| 20 | PostgreSQL persistence and versioned migrations | Repeatable migrations and restart-safe transactions — **Owner approved** |
| 21 | Project, agent and dependency DAG | Missing/cyclic dependency rejection and ready-task selection — **Owner approved** |
| 22 | Worker claim, lease and fencing | Exclusive claim, expiry, idempotent/stale completion checks — **Owner approved** |
| 23 | Retry, timeout, cancellation and pause/resume | Bounded retries and safe dispatch/checkpoint control — **Owner approved** |
| 24 | Event log/outbox, snapshot and SSE | Cursor ordering, reconnect and duplicate/gap recovery — **Owner approved** |
| 25 | Artifact registry, review and revision lineage | Review bound to immutable digest and attempt lineage — **Awaiting owner acceptance** |
| 26 | Budget reservation and cost ledger | Fail closed without approved limits; uncertain-cost reconciliation |
| 27 | Authentication and authorization | Director/worker/observer boundaries and redacted logs |
| 28 | Control Center backend integration | Live snapshot/events, offline fallback and manual review gates |

Step 25 is awaiting owner acceptance. Steps 26–28 remain pending; no paid provider, public deployment, or actual remote worker runs
are implied.
