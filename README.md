# KODE

**KODE** is a local-first, open-source code analysis and testing workspace with an optional local Ollama AI assistant. The repository includes a Python CLI, a FastAPI backend, and a React/TypeScript web interface.

> **Release status: pre-1.0 / alpha.** KODE is not yet a general-purpose IDE, autonomous coding agent, or production-hardened multi-user web service. Research Mode, browser end-to-end tests, and production frontend distribution remain planned work. Do not expose its API to a network.

## What works today

- Upload a project ZIP or selected Python files to a local workspace, then inspect static analysis findings.
- Run supported tests, coverage, and mutation checks via restricted Docker backends when the required images and dependencies are available.
- Review failures, logs, structured test results, and downloadable reports.
- Ask the optional Ollama-backed AI assistant about failures and code; chat tasks are queued, pollable, and cancellable. Suggested changes are **not applied automatically**.
- Inspect and manage uploaded project files (add, rename, or delete); the web UI does **not** yet provide a full text editor or Git-aware patch approval workflow.
- Use the Python CLI (`kode` or the compatibility alias `catch`) for additional analysis and testing features.

## Requirements

- Python **3.12 or 3.13**, Git, and PowerShell for the provided Windows launcher.
- Node.js and npm compatible with the checked-in `frontend/package-lock.json` (Node 22 is used in CI).
- Docker with an appropriate prebuilt execution image to run tests from the web interface. Static analysis does not require Docker.
- Optional: [Ollama](https://ollama.com/) with a locally installed supported model for AI chat.

## Install from a trusted checkout

From the KODE repository root:

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[runtime,web,dev]"
npm.cmd ci --prefix frontend
.\Start-KODE.ps1
```

The launcher starts the backend on `127.0.0.1:8000` and the **Vite development server** on `127.0.0.1:5173`; it may also launch a local Ollama service when installed. The app remains usable for non-AI analysis without Ollama. These are development/local-only commands, not a production deployment or installer.

### Linux / macOS (development)

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[runtime,web,dev]'
npm ci --prefix frontend
.venv/bin/python -m uvicorn catch.web.app:app --host 127.0.0.1 --port 8000 &
npm run dev --prefix frontend -- --host 127.0.0.1
```

If you only need the Python CLI, install the project without the optional web dependencies. For static analysis try `kode analyze --help`; see [development documentation](docs/development.md) for quality gates.

## Run checks

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
```

CI checks the Python matrix on Ubuntu and Windows and independently builds the frontend on Node 22. The existing frontend ESLint baseline still needs cleanup before making lint a blocking CI gate.

## Safety and privacy

KODE is designed for **single-user loopback operation**. Its current web API has no authentication or user isolation; it must **never** be bound to `0.0.0.0` or exposed through a public tunnel. The web API rejects untrusted Host headers and cross-origin browser requests, but this is **not** a replacement for authentication. Uploaded project source and results currently reside in the OS temporary directory under `catch-web-v2`; inspect that data before sharing or backing up your system. Some testing actions execute untrusted project code inside Docker; Docker is not a perfect security boundary. AI prompts and selected project evidence are sent to the locally configured Ollama API. Review sensitive source before submitting it.

See [security boundaries](docs/security.md), [known limitations](docs/limitations.md), and [production-readiness audit](docs/production-readiness.md).

## Project status and scope

The project retains the historical `catch` Python package and CLI alias for compatibility. Its current web UI still includes functionality developed under the CATCH name. These are not separate repositories to modify during installation.

- Current Python package version: **0.1.0 (alpha)**.
- Research Mode: **not yet implemented**.
- Public KODE v1.0 release: **not yet approved**.

Please report bugs via [GitHub Issues](https://github.com/ihabyehia-dev/KODE/issues) and follow [CONTRIBUTING.md](CONTRIBUTING.md) when contributing. Licensed under [MIT](LICENSE).
