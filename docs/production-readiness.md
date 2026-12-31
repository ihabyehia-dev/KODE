# KODE production-readiness baseline audit

**Snapshot:** Git-tracked archive of `origin/main` at commit `51c7fb4`, merged PR #5 (31 December 2026). **Status:** NOT READY for public v1.0. This is a static source inspection, not an independently completed security assessment or fresh end-to-end test run.

## Verified repository evidence

| Area | Finding | Evidence | Release impact |
| --- | --- | --- | --- |
| User onboarding | Root README contained instructions to overwrite `C:\Users\User\CATCH-FINAL` with an unrelated CATCH patch. | Original `README.md` | **Blocker; corrected in this PR.** |
| Product identity | Packaging says `kode-testing 0.1.0`, classifier `Alpha`, while FastAPI says `CATCH Web V2` version `0.7.0`; documentation predominantly describes CATCH. | `pyproject.toml`, `src/catch/__init__.py`, `src/catch/web/app.py`, `docs/` | **Blocker:** decide public naming/version before v1.0. |
| Product scope | Uploaded-project analysis/testing/chat is implemented; no repository-aware Research Mode, full code editor, or approval-based patch application is identifiable in the frontend/API. | `frontend/src/App.tsx`, `src/catch/web/app.py` | **Blocker if advertised as an AI coding IDE.** Scope release honestly. |
| Production frontend | `Start-KODE.ps1` launches Vite with `npm run dev`; FastAPI does not mount bundled React assets. | `Start-KODE.ps1`, `frontend/vite.config.ts`, `src/catch/web/app.py` | **Blocker:** production static serving, packaging, clean install. |
| Frontend CI | Existing CI exercises Python only; frontend lacks a blocking build gate. | `.github/workflows/ci.yml` | **Blocker; build gate added in this PR.** |
| Frontend lint and E2E | ESLint exists but not in CI; no configured browser E2E runner in `frontend/package.json`. Historical local frontend lint errors remain. | `frontend/package.json`, CI | **Blocker:** fix relevant lint and add browser smoke/critical path tests. |
| Browser API exposure | API lacks authentication and was not enforcing trusted Host or Origin headers; destructive endpoints and model-download endpoints are accessible over HTTP. | `src/catch/web/app.py`, `queue_chat_api.py` | **High:** local-only defense-in-depth added; must retain loopback binding. Remote/multi-user operation unsupported. |
| Workspace persistence | Web state is under OS temp directory `catch-web-v2`, which could collide with another local CATCH instance; no migration/backup/recovery contract. | `src/catch/web/app.py` | **Blocker:** design KODE-specific persistent state with safe migration/rollback. |
| Runtime execution | Tests run through restricted Docker; Docker is not a perfect isolation/security guarantee. | `src/catch/web/app.py`, `docs/security.md` | Require explicit operational guidance, threat-model review, and failure-path tests. |
| AI queue | Live local Ollama completion, cancellation and retry were confirmed in the earlier development workflow; queue is in-memory and polling-based. | `queue_chat_api.py`, `queue.py`, prior manual logs | Validate shutdown/restart semantics, task retention, errors, model failures, and browser behavior. |
| Release | Wheel validation checks Python imports and CLI, not production web assets or a complete fresh app install. | `tools/verify_distribution.py`, `MANIFEST.in` | **Blocker:** release artifact and clean install smoke test. |

## Proposed PR milestones (subject to verification)

1. **PR #6: Safety and baseline** — correct README, make Ollama optional at startup, add Host/Origin guard with tests, add frontend build to CI, record this audit. No claim of production readiness.
2. **PR #7: State and security hardening** — separate KODE storage from legacy CATCH safely; robust settings, lifecycle/shutdown, request budgets, cross-platform filesystem safety, sensitive-data and Docker threat-model review.
3. **PR #8: Research Mode** — a scoped, read-only, evidence-citing repository investigation workflow, with bounded search/context and optional local AI; reuse the queue, cancellation, and rigorous regression tests. No silent execution or auto-writes.
4. **PR #9: Release UX and frontend quality** — production asset serving/packaging, removal of Vite dev dependency in release mode, frontend lint cleanup, component and browser critical-path tests, clear feature messaging.
5. **PR #10: Release engineering** — clean Windows/Linux install, reproducible dependencies where practical, versioning consistency, security/dependency checks, documented Docker and Ollama prerequisites, release artifacts, rollback and upgrade guidance, and final go/no-go.

The PR numbers are planning labels, not existing pull requests. Split work further if review or risk demands it. Do not mark requirements done without fresh evidence.

## Required v1.0 gates

- No unresolved critical or high-severity vulnerabilities in the intended single-user local deployment.
- UI and backend contracts match, with successful project upload -> analysis -> Docker test -> report -> queued AI -> cancellation/retry browser coverage.
- All required functionality for advertised scope implemented; Research Mode tested or explicitly excluded from v1.0 claims.
- CPU/RAM/disk/time and queue limits, shutdown/restart, and model unavailability handled safely.
- Python CI matrix, frontend build/lint, security regression checks and browser end-to-end smoke tests pass.
- Real clean-install packaging and documentation verified on Windows and Linux; no Vite dev server required for released frontend.
- KODE-specific persistence/migration strategy validated; no data loss or unexpected legacy CATCH interference.
- License, version number, release notes, privacy posture and known limitations are accurate.

## Scope warning

This repository currently functions primarily as a local analysis/testing application with AI-assisted explanations. Do not describe it as a full autonomous coding workspace until editing, diff review, repository-aware research, and associated controls actually exist.
