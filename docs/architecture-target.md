# Target system architecture — Phase 1 / Step 02

Status: approved by product owner; implementation pending. Date: 2026-12-17.
Baseline: ce78867cfb23ab79e7bcad66021cb0b67019cb07.
This document extends the existing Foundation ADR; it does not claim implementation.

## Goals and constraints

Reusable agentic game production system, with Project Mansion as first consumer.
Fixed isometric pixel-art studio: every agent has an office with a door to a shared hallway; no XP, room upgrades or spatial progression. Visual feedback represents production, success and risk. Browser local time and optional local weather affect only atmosphere, never job outcomes.
Human approval before integrating production artifacts or activating paid services. For implementation of the factory itself, owner-authorized routine steps may commit directly to main after available local checks; large or risky changes use review branches/PRs. Step acceptance remains an explicit human gate. GitHub Actions is out of scope; local Jenkins installation is deferred until the owner's PC is available. Keep public repository free of secrets, proprietary project assets and private operational data.

## Architecture

```mermaid
flowchart TD
  UI["Vue 3 / TypeScript control center"] --> API["Python FastAPI control plane"]
  UI --> SCENE["Phaser 4 / Tiled fixed studio"]
  API --> DB[("PostgreSQL: authoritative state")]
  API --> ORCH["Workflow orchestrator"]
  ORCH --> DB
  WORKER["Worker runtime: local or remote"] --> API
  WORKER --> PROVIDERS["Mock / AI provider adapters"]
  WORKER --> TOOLS["Isolated Codex / Blender / Unreal tools"]
  WORKER --> STORE["Artifact store"]
  API --> STORE
  API --> GIT["GitHub adapter: branch / PR"]
  JENKINS["Future local Jenkins"] --> API
  WEATHER["Optional weather adapter"] --> UI
```

## Technology decisions

- Frontend: Vue 3, TypeScript, Vite; Phaser 4 for the 2D scene; Tiled for fixed map data. Pin compatible versions and verify tilemap, depth sorting, input and pixel scaling in the frontend spike. No React, Unity or Unreal dependency in control center.
- Backend: use Python + FastAPI rather than introducing a second runtime with ASP.NET Core; existing Python workflow can be extracted into a framework-independent domain layer. REST/OpenAPI commands and queries, SSE for one-way live updates. Polling fallback; no WebSocket unless a concrete bidirectional requirement emerges.
- Persistence: keep SQLite for existing local prototype; target PostgreSQL for multi-worker deployment, explicit migrations and transactional job leases. Start without RabbitMQ/Redis; use durable DB queue and outbox with bounded polling. Revisit broker only with measured need.
- Artifact storage: local filesystem adapter for development, S3-compatible adapter later; store only metadata and immutable checksums in database. No new paid infrastructure.
- Runtime: modular monolith control plane, separate worker processes; provider-neutral agent interfaces. OpenAI Agents SDK and Codex are optional adapters, not the source of job state. Blender and Unreal run in isolated worker environments. No API subscription or paid call enabled by default.
- Delivery: Docker-compatible control plane, local native Windows workers for engines, GitHub small direct commits for routine factory development, branch/PR workflow for risky changes and production artifacts, local Jenkins later. Cloud hosting is a deployment target, not provisioned now.

## Module boundaries

Control plane modules: projects, agent registry, workflows/tasks, worker leases, artifacts/reviews, budget ledger, event log/outbox, authentication/authorization, GitHub adapter. Domain contains state transitions and invariants; application layer coordinates use cases; infrastructure supplies repositories, providers and storage; API is transport only.
Workers never write the database directly. They claim capabilities through authenticated API calls, renew leases, report progress and submit results. They do not own durable workflow state.
UI is separated into Vue operational panels, typed API client/state store, Phaser scene, map data and scene-ambience module. The scene consumes normalized state; it cannot authorize commands or access provider secrets.

## Execution and state contracts

Task states: queued, leased, running, awaiting_review, approved, rejected, complete, failed, canceled. Waiting for dependencies is derived from the dependency graph; pause stops new dispatch, active tasks checkpoint or cancel at safe boundaries. Revisions create a new attempt/artifact lineage rather than overwriting reviewed content.
A project workflow is a DAG. Validate missing references and cycles; dispatch only ready nodes. Each attempt has unique ID, lease expiry, fencing token, idempotency key, timeout, capability requirements and budget reservation. Claim and state transition are atomic. External work occurs outside DB transactions. Expired leases are reconciled; stale results are rejected. Side-effecting external operations need provider idempotency or reconciliation; do not promise exactly-once external execution.
Persist state transition and outbox event in one transaction. Use monotonically increasing event sequence and schema version. Snapshot includes event cursor; reconnect SSE with last event ID; resnapshot on retention gap. Clients deduplicate events. Events include project, task, agent, attempt, status, timestamp and safe payload. No secrets or raw prompts in UI logs by default.

Initial HTTP contract candidates (not implemented): GET /projects/{id}/snapshot; GET /projects/{id}/events; POST /projects/{id}/tasks; POST /tasks/{id}/reviews; POST /projects/{id}/pause; POST /projects/{id}/resume; POST /workers/claim; POST /attempts/{id}/heartbeat; POST /attempts/{id}/result. Mutations require auth, idempotency and state validation. Reviews bind actor, decision, artifact digest and note. Completion follows approved output integration, not simply provider success.

## Agent and office model

Agents are role definitions plus runtime instances, capabilities and permissions. Candidate fixed roles: Orchestrator, Developer, Game Designer, Concept Artist, Environment Artist, 3D Asset, Material/Texture, Narrative, Sound, Integration, QA, Build, Cost Control, Documentation. Start with orchestrator and mock developer; inactive offices can appear offline. Review Room is a director interface, not an autonomous approval agent. Exact room count/layout is deferred to Step 05.
Visual state is derived from backend events: idle, working, waiting, communicating, review required, success, failure, paused, offline, budget blocked. Communication movement requires a real handoff event; door state and success/risk indicators must not imply nonexistent operations. Atmospheric weather is separate from operational indicators.
Design vocabulary: isometric pixel art, 16-bit management game, cutaway studio, shared hallway, open and closed doors, chibi agent sprites, midnight navy palette, warm amber lighting. Fixed map and accessible Vue detail panels; reduced-motion option. Local clock controls day/night; optional coarse location or selected city for weather, opt-out and neutral fallback; no precise location persistence. Step 16 uses an optional city-selected Open-Meteo free non-commercial prototype adapter with a neutral offline fallback; no paid calls or automatic location permission prompts. Production/commercial weather provider remains undecided.

## Cost, security and review

Mock provider is default. Paid execution denied without explicit provider enablement and a positive approved task/project budget. Reserve estimated maximum before dispatch, record actual or uncertain charges, reconcile before releasing unknown reservations; retry limits and spend caps apply across attempts. No paid resources provisioned by this step.
Separate director, worker and observer permissions; short-lived worker credentials; allowlisted capabilities and isolated worktrees; no autonomous merge, secret access, shell/network by default. External content and agent output are untrusted. Validate schemas, paths, sizes, hashes, provenance and licenses. Audit review and changes, redact logs. No public deployment before authentication and security tests.
Production artifact integration and risky development PRs require manual owner approval. Routine authorized factory steps use direct, reversible main commits; the owner reviews each result before the next step. No GitHub Actions or paid CI. Until Jenkins is installed, run local test commands and record actual evidence in the step issue or PR. Existing workflow removal and README reconciliation belong to Step 03. Do not request hosted Actions execution. Remove the obsolete workflow; confirm repository Actions is disabled before opening PRs if needed.

## Delivery gates

Step 03: repository boundaries and removal of obsolete CI configuration. Steps 04–06: design standards, fixed floor plan, concept approval. Steps 07–17: mock-driven frontend, scene and atmosphere. Define a versioned mock snapshot/event contract before UI implementation, then contract-test against backend later. Steps 18–28: extract Foundation domain, persistence, leases, events, review, cost and security. Steps 29–39: provider/engine integrations. Steps 40–45: deployment, Jenkins and autonomous execution. Steps 46–50: reference game.
Preserve existing seven CLI tests and mock semantics during refactor. New gates: dependency DAG, duplicate/stale lease results, event reconnect, approval digest, spend denial, unauthorized calls, frontend state mapping and weather fallback. No production code or tests changed by this architecture proposal.

## Open decisions

Approved: Python/FastAPI single backend; PostgreSQL-only queue initially; REST + SSE; modular monolith and separate workers. Exact package versions, identity provider, production weather provider, hosting, storage vendor, office count and Jenkins configuration remain deferred. The public repo remains unchanged in visibility. Branch protection settings are not modified.
