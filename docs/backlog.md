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

## Phase 2 remaining frontend steps

- Step 12 — Camera, zoom and pan.
- Step 13 — Offices, doors and interactions.
- Step 14 — Agent characters and animations. **Owner approved.**
- Step 15 — Time-based dynamic lighting. **Owner approved.**
- Step 16 — Weather and window effects. **Owner approved.**
- Step 17 — Success, production and risk effects.

Each step needs explicit owner acceptance before starting the next.
