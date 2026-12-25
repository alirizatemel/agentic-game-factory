# Repository layout — Phase 1 / Step 03

This is a staged monorepo, not a collection of installed services. Preserve the working Foundation CLI and its import path until the domain extraction step. Each placeholder README defines ownership; no empty packages, dependency installs or runtime services are implied. Step 18 separates the Foundation layers within the existing package; see [backend foundation](backend-foundation.md).

| Path | Responsibility |
| --- | --- |
| game_factory/ | Existing Python CLI and future backend/domain modules; preserve python -m game_factory |
| tests/ | Existing Python regression suite; later backend and contract tests |
| apps/control-center/ | Vue 3 + TypeScript + Vite shell and Phaser 4 scene; scaffold at Step 07 |
| contracts/ | Versioned snapshot/event and API schemas; mock contract before frontend implementation |
| workers/ | Separate capability-based worker entry points; Blender, Unreal and Codex adapters later |
| assets/factory/ | Fixed studio Tiled maps, pixel-art sprites and provenance; source assets only |
| infra/ | Future deployment and local Jenkins configuration; no cloud provisioning |
| docs/ | Architecture, ADRs, design specifications, backlog and review evidence |

Frontend operational panels and scene modules remain in one application initially. Backend stays in game_factory rather than moving the CLI and breaking imports. Add Python packaging and framework dependencies only when needed. Use one lockfile per ecosystem when dependency installation begins. Generated assets, databases, secrets and builds stay out of Git; track source/licensing metadata for public assets. Do not introduce Git LFS billing without approval.

## Local verification

From repository root with Python 3.11 or newer:

```sh
python -m unittest discover -s tests -v
```

Run this before review whenever the execution environment supports it. Record OS, runtime version, command, result and commit in the step issue or PR. A test not run is not a pass. No GitHub Actions, paid CI, or external API calls. Jenkins on the owner's Windows PC will be configured in a later approved step. Do not add a fake Jenkins pipeline before the worker environment is available.

## Review gates

Step 03 changes layout and documentation only; existing Python files and tests must remain byte-for-byte unchanged. Step 04 defines UI standards; Step 05 fixed room map; Step 06 visual concept. Step 07 installs frontend tooling. No step advances before owner approval. Routine authorized steps use direct, reversible commits on main. Use a separate branch and reviewed PR for large or risky work. Human step acceptance and production artifact review remain mandatory.
