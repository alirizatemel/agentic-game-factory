# ADR 0001: Mock-first workflow with a local durable checkpoint

Status: accepted for the Foundation slice only.

## Context

We need a repeatable first run before using an LLM, a game engine, remote
workers or a control panel. Approval must survive a process restart. The
owner forbids paid services or paid API calls without explicit approval.

## Decision

Use Python 3.11+ and SQLite without dependencies. The CLI drives a
single-host state machine. The deterministic mock has no network access
in its implementation and must not be replaced by external I/O within
the transaction. Use a unique request key, SQL constraints and a
transaction for state/checkpoint/audit/one-artifact-per-job. Bind review
to the digest. Only an approved artifact can complete. Retry up to three
times in separate calls; validation and terminal failures have distinct
CLI exit codes.

## Alternatives and consequences

PostgreSQL plus a broker would support independent workers, but add
infrastructure before the workflow is validated. An in-memory orchestrator
would be smaller but could not demonstrate durable approval. An SDK-first
design would require a provider before the application's accounting and
permissions are tested. SQLite is not our eventual cross-host queue; the
remote lease, distributed idempotency, auth and cost instrumentation are
explicit later work. Keep state transitions decoupled from a real provider
and test migrations against this public behavior.
