# KODE v1.0.0 Release Candidate

## Verified
- Nine development and documentation pull requests merged.
- Two independent Windows installations completed successfully.
- Frontend production builds and targeted security regression tests passed.
- KODE Studio loaded successfully in Chrome on isolated loopback ports.
- ZIP project import, project file discovery, and project-aware Ollama chat tested.
- Existing Ollama models detected and used successfully.

## Known limitations and accepted risks
- Single-user, localhost-only application without user authentication. Never expose the API publicly.
- Four low-severity npm advisories affect transitive KaTeX dependencies. No forced compatibility-breaking override was applied.
- Model download initiation and progress were observed; installation completion was not verified.
- Some complete end-to-end workflows, including Docker verification, remain unverified.

## Required before publishing
- Build and verify the v1.0.0 wheel and source distribution.
- Confirm GitHub CI and release-candidate artifact checks.
- Review release notes and publish the GitHub Release with downloadable assets.

**Status: RELEASE CANDIDATE / NOT YET PUBLISHED.**
