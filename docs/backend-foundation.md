# Backend foundation — Phase 3 / Step 18

Owner accepted Phase 2 on 2026-12-25. Step 18 was accepted by the owner on 2026-12-25 after 18/18 Windows tests passed.
The approved target architecture remains unchanged: Python/FastAPI,
PostgreSQL, REST + SSE, modular monolith, separate workers, local Jenkins.

## Current boundary (implemented)

```mermaid
flowchart LR
    CLI["CLI / __main__.py"] --> APP["WorkflowService / application.py"]
    APP --> DOMAIN["Pure domain.py"]
    APP --> PORT["WorkflowRepository / ports.py"]
    APP --> MOCK["Deterministic mock_provider.py"]
    SQLITE["sqlite_repository.py"] -. implements .-> PORT
    SQLITE --> DB[("Existing SQLite file")]
    CLI --> SQLITE
```

- **Domain:** typed job states, immutable canonical artifact, input/replay
  checks, run/attempt/retry rules, digest-bound human review. No SQLite,
  CLI, web framework or provider import.
- **Application:** submit, run, review, show use cases; coordinates the
  persistence port and the fixed mock adapter. No SQL or HTTP.
- **Port:** typed transaction, job, artifact and audit operations.
- **SQLite adapter:** existing three tables, unchanged SQL schema,
  parameterized queries, write serialization via BEGIN IMMEDIATE and
  consistent read snapshots; status, artifacts and audit commit together.
- **CLI:** same commands, defaults, JSON result shapes and exit codes.
  The mock-only provider choice remains fail-closed.

The prototype still executes its bounded, side-effect-free mock within
the single-host writer transaction. This is not a general provider
interface or worker lease. Do not put external or slow providers inside
the transaction. Remote work, PostgreSQL, authenticated review, immutable
revision lineage, budget reservation, and REST/SSE are later steps.
Existing SQLite database files require no migration. An operator must
still use the actual artifact digest and note before completion. The audit
is not an authenticated or independently tamper-proof security log.

## Local verification

From repository root (Python 3.11+; standard library only):

```sh
python -m unittest discover -s tests -v
```

- Original seven end-to-end CLI test assertions preserved; the concurrent
  test now explicitly closes its inspection connection for Windows cleanup.
  The legacy-schema fixture also closes its connection after committing.
  Python's SQLite connection context manager manages transactions, not
  connection lifetime; use explicit closing for file-backed test fixtures.
- Six pure domain checks cover all statuses, retry ceiling, canonical JSON
  and digest, review gate, submission/replay and note limits.
- Three application checks with a test-only in-memory repository exercise
  use cases independently of SQLite, transactional failure and rejection.
- Two SQLite integration checks cover old-schema restart/approval and
  rollback of job state, artifact and audit after an injected failure.
- A separate actual pre-refactor CLI database generated before the change
  was opened after the change; `show` was byte-identical and the old
  artifact digest could still be reviewed and completed.

Step 18 required no package installation, database migration, UI code change,
GitHub Actions, paid provider request or hosted infrastructure. The owner
verified all 18 tests on Windows (Python 3.14, 5.872 seconds) after the cleanup
fix. For the optional local HTTP layer see [Step 19](backend-api.md).
