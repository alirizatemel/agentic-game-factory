# Foundation architecture

Historical baseline: see [approved target architecture](architecture-target.md) for current decisions. Local verification replaces hosted CI.

## Boundaries and ownership

Product owner / Game Director reviews artifacts and approves merges. The
orchestrator owns job states, idempotency keys, retry limits and artifact
metadata. A mock developer provider transforms a validated brief into a
versioned scene-brief artifact. It cannot access credentials, network,
shell, GitHub, project source, or spend money. The CLI is the operator
surface and the SQLite store is the authoritative local checkpoint.

```text
submit -> queued -> generation -> awaiting_review -> approved -> complete
              ^         |                  |
              |         |                  +-> rejected
              +-- retry +-> failed (attempt ceiling)
```

The generated artifact is immutable for the job. Approval is tied to its
SHA-256 and written with a note. The same transaction persists the artifact,
state and audit event: a process crash before commit cannot leave a partially
accepted result. The mock does not produce an actual game asset. This is an
application-level audit log in a local database, not an independently
tamper-proof security log or authenticated approval system.

## Technology check

- The [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/human_in_the_loop/)
  can pause/resume tool calls with human approval. Add it as an optional
  provider adapter; do not make an SDK run the source of product job state.
- [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
  is a candidate developer worker. Limit it to an isolated checkout,
  structured outputs, bounded runtime and no production or merge authority.
- [Unreal Editor Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python)
  is editor automation, not gameplay. Keep it separate from gameplay
  C++/Blueprints and from a packaging worker using
  [UAT BuildCookRun](https://dev.epicgames.com/documentation/en-us/unreal-engine/build-operations-cooking-packaging-deploying-and-running-projects-in-unreal-engine).
- [Blender command-line docs](https://docs.blender.org/manual/en/dev/advanced/command_line/arguments.html)
  expose headless mode and an explicit nonzero Python error exit. Pin the
  installed version and use allowlisted scripts in a separate worker.

These are official-document checks, not successful local SDK, Codex,
engine, Blender, or Windows packaging runs.

## Planned cloud and worker separation

After the single-host slice, move durable job state to PostgreSQL (candidate;
evaluate at the deployment checkpoint) and give remote workers short-lived,
least-privilege leases. The worker request needs job ID, attempt ID,
idempotency key, artifact contract, allowed capabilities, timeout and
budget reservation. The result needs artifact hash, size, source/license
provenance, test outputs, provider/version, and measured spend. Persist
dispatch and completion atomically with state transitions; reconcile expired
leases and duplicate worker messages. Do not wrap slow external calls in
database transactions. Typed adapters should serialize/validate input and
output and measure time and cost. Absent limits, secrets, credentials or
spend authorization must deny external execution. Remote auth should
separate director, workers, and read-only observers.

Use an independent Windows worker for UE editor/headless tests and Win64
packaging; a cloud GPU worker may be added only after cost approval. Workers
are replaceable and never own the workflow state. Core tasks should proceed
on managed infrastructure while the owner's computer is offline.
Defer a Vue control center, ASP.NET Core, RabbitMQ and S3 until the
workflow and scale justify them. Any different architectural direction,
new external capability or hosting/spending decision is a separate review.

## Milestones and review gates

| Milestone | Exit check |
| --- | --- |
| 0 Foundation | Clean checkout runs local tests and a replay-safe zero-cost workflow; repository visibility and security settings verified. |
| 1 Core orchestration | Durable dependency DAG with bounded retries/timeouts; lease expiry and worker replay fixtures pass. |
| 2 Human review | Authorized approval/rejection and revision history; changed artifact cannot use old approval; budget enforcement blocks unapproved spend. |
| 3 Asset production | Validated image/mesh artifact has provenance, checksum and repeatable Blender validation. |
| 4 Engine integration | Worker imports an asset, captures a scene, and packages a Win64 build; failures are surfaced. |
| 5 Control Center | Director can inspect artifacts, logs and spend, pause jobs and approve or request revision. |
| 6 Project Mansion | Director tests first-person Windows build with entrance, five rooms, dynamic corridor, interactions, and atmosphere. |

## Foundation source checks — 2026-12-17

| Candidate | Verified documentation and boundary |
| --- | --- |
| [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) | CLI supports unattended script/CI integration and machine-readable output. A future adapter should use an isolated worktree, bounded execution and structured results, without merge credentials. |
| [OpenAI Agents SDK review flow](https://openai.github.io/openai-agents-python/human_in_the_loop/) | A run can pause on a tool decision and resume from serialized state. That state is not the application's job, budget, or artifact ledger. Keep the SDK behind a provider port. |
| [Unreal Editor Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python) | Use editor automation for asset import and scene assembly, not runtime gameplay. Test a pinned editor worker separately. |
| [Unreal build operations](https://dev.epicgames.com/documentation/en-us/unreal-engine/build-operations-cooking-packaging-deploying-and-running-projects-in-unreal-engine) | Use AutomationTool BuildCookRun for packaging on a separately verified Windows worker. |
| [Unreal MCP](https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor) | Optional local editor tool, not an authenticated remote API. Do not expose or tunnel its listener. |
| [Blender command-line arguments](https://docs.blender.org/manual/en/5.1/advanced/command_line/arguments.html) | A pinned background worker can fail explicitly on Python errors. Use allowlisted scripts; disable automatic script execution on data files. |

These checks establish documented capabilities, not live integrations. The
Foundation acceptance run exercises only the mock workflow on managed Linux.
