# KODE v1.0 Release Progress — Final Planned PR #7

Base: `44cc854`, branch `feat/kode-v1-production-release`.

## Implemented in the first integration batch

- New project-snapshot editor API: read, optimistic-hash conflict detection, preview, explicit apply, private candidate copy and rollback through existing project machinery.
- Existing queue-backed Ollama can suggest a **draft** full-file edit without writing it to disk.
- Read-only bounded project-wide lexical research and evidence-cited AI question workflow.
- Workspace and Research interface integrated into existing React navigation.
- Browser-local saved conversations; server-side project snapshots moved from OS temp to `~/.kode/data` (override with `KODE_DATA_DIR`); explicit dry-run legacy migration utility.
- Production static-asset fallback in FastAPI, production-oriented PowerShell launcher, and a release-candidate workflow for embedding frontend assets in the Python wheel.
- New API/security regression tests.

## Verified so far

- Focused API regression tests are run in this environment and recorded in the response delivering this batch.
- Frontend TypeScript build is **not verified** in this environment because npm dependencies were unavailable; Windows and GitHub CI must run it.
- Ruff/Mypy and full test suite require local or CI verification. Do **not** mark these as passed based on previous PRs.

## Open release blockers — do not merge v1.0 prematurely

- Complete React type checking and ESLint, fix all new and release-relevant existing errors.
- Validate Windows and Linux launch/installation and production SPA delivery.
- Verify packaged wheel includes built React UI, CLI, runtime dependencies and clean install.
- Browser E2E coverage for upload, research, edit preview/approval and AI cancellation.
- Full backend suite/CI and dependency vulnerability review.
- Review threat model, data migration, restart behavior, and persistent chat semantics.
- Real local Ollama smoke tests and final release acceptance; no v1.0 tag until GO.

**Status: IN PROGRESS / NO-GO.** All work remains on the same planned PR #7 branch.
