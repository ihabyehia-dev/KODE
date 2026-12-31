# Contributing to KODE

Thank you for helping improve KODE, a local-first AI-assisted coding, analysis, and testing workspace. The first public release, [v1.0.0](https://github.com/ihabyehia-dev/KODE/releases/tag/v1.0.0), was published December 31, 2026. The legacy internal Python package name `catch` and CLI alias remain intentional compatibility interfaces.

## Before contributing

- Search existing [KODE issues](https://github.com/ihabyehia-dev/KODE/issues) before filing a duplicate. Discuss substantial behavior changes before implementing them.
- For bug reports, include a minimal reproduction, expected and observed results, KODE version or commit, operating system, Python version, and the relevant backend (local, Docker, or Ollama) when applicable.
- Never post credentials, tokens, confidential source code, unredacted prompts, or private reports. Read the [security guidance](docs/security.md) and [known limitations](docs/limitations.md).
- KODE is a local-only, single-user app. Do not expose its unauthenticated API publicly.

## Development setup

Use a trusted checkout, Git, Python 3.12 or 3.13, and Node.js/npm for the web interface (Node.js 22 is used in CI).

### Windows PowerShell

```powershell
git clone https://github.com/ihabyehia-dev/KODE.git
cd KODE
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[runtime,web,dev]"
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
```

If `py` is unavailable, use a local Python 3.12 or 3.13 interpreter explicitly. For the browser-based workflow, see the [README quick start](README.md#quick-start) and run `Start-KODE.ps1` from a trusted PowerShell session.

### Linux / macOS (development)

```bash
git clone https://github.com/ihabyehia-dev/KODE.git
cd KODE
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[runtime,web,dev]'
npm ci --prefix frontend
npm run build --prefix frontend
```

For Docker-backed integration, see [Docker setup](docs/pytest-docker.md) and [Scope](docs/scope.md). Skipped Docker tests do not demonstrate Docker integration success. Ollama is optional for AI features.

## Quality checks

Run these from the repository root in your development environment:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
```

Use `.venv/bin/python` and `npm` on Linux/macOS. Include targeted regression tests for behavior changes. Preserve typed contracts, deterministic outputs, conservative dependency semantics, trust boundaries, and resource restrictions. Do not weaken a security check simply to make tests pass.

For architecture and conventions, see [architecture](docs/architecture.md), [engineering decisions](docs/decisions.md), and [development](docs/development.md).

## Pull requests

- Create a focused branch from current `main`. Do not push feature changes directly to `main` or rewrite published tags.
- Explain the motivation, user-visible effect, scope, and remaining limitations.
- Update public docs when commands, installation requirements, capabilities, or security assumptions change.
- Report tests you actually ran, failures, and relevant skips. Never describe unexecuted checks as passed.
- Let GitHub CI complete and respond to review feedback before merging.
- For documentation-only changes, avoid touching application code and check Markdown links and rendered formatting.

KODE is distributed under the [MIT License](LICENSE). Contribute only material you are authorized to submit under that license, and disclose relevant external sources where appropriate.
