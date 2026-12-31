# KODE v1.0.0 - Published Release Record

**Status:** Published December 31, 2026.

**Git tag:** [`v1.0.0`](https://github.com/ihabyehia-dev/KODE/tree/v1.0.0)

**Release page:** [KODE v1.0.0](https://github.com/ihabyehia-dev/KODE/releases/tag/v1.0.0)

**Main merge commit:** `1835ee6c973b0c5bcde069bb1910e597f6537360`

**Release PR:** [#10](https://github.com/ihabyehia-dev/KODE/pull/10)

This is a historical record of verification and known gaps at the time of publication, not a guarantee of comprehensive security or platform support. The published tag and assets should remain unchanged; post-release fixes belong in later commits and versions.

## Verified before publication

- Ten development/release pull requests were merged, culminating in PR #10.
- Two independent Windows installation checks passed.
- Frontend production builds and targeted security regression tests passed.
- KODE Studio loaded in Chrome on isolated loopback ports.
- ZIP project import, file discovery, existing Ollama model detection, and project-aware chat were exercised.
- The Python v1.0.0 wheel and source archive were built locally; wheel installation, CLI version, and packaged frontend asset references were verified.
- The tag-triggered GitHub Actions workflow passed against merge commit `1835ee6c973b0c5bcde069bb1910e597f6537360` ([run 52951370054](https://github.com/ihabyehia-dev/KODE/actions/runs/52951370054)).
- CI-generated v1.0.0 wheel and source archive were attached to the published GitHub Release.

## Known limitations and accepted risks

- KODE is for one trusted user on localhost. Its web API has no user authentication. **Never expose it to a LAN, reverse proxy, or public tunnel.**
- Four low-severity npm advisories were observed in transitive KaTeX dependencies; a forced, potentially breaking override was not applied to v1.0.0.
- Model download initiation and progress were observed, but full download completion was not verified.
- Docker-backed verification and some full end-to-end workflows were not independently confirmed during release validation.
- A passing test, completed static analysis, or an AI suggestion is not proof of correctness or security.
- The distributed wheel is a Python package, not a native Windows installer.

## After the release

Documentation corrections, real-user feedback, post-release regression checks, and a future review of the KaTeX advisories are appropriate next steps. Code corrections require a new patch or minor version; do not silently replace the `v1.0.0` tag or its release artifacts.
