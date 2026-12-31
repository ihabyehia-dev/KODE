# KODE

**KODE** is a local-first, open-source code analysis and testing workspace with an optional local Ollama AI assistant. The repository includes a Python CLI, a FastAPI backend, and a React/TypeScript web interface.

> **Release status: pre-1.0 / alpha.** Research Mode and the review-before-apply editor are implemented on the v1.0 release branch but are **not yet approved for public production release**. The project is a single-user local workspace, not a multi-user server. Do not expose its API to a network.

## What works today

- Upload a project ZIP or selected Python files to a local workspace, then inspect static analysis findings.
- Run supported tests, coverage, and mutation checks via restricted Docker backends when the required images and dependencies are available.
- Review failures, logs, structured test results, and downloadable reports.
- Ask the optional Ollama-backed AI assistant about failures and code; chat tasks are queued, pollable, and cancellable. Suggested changes are **not applied automatically**.
- Edit UTF-8 project snapshot files in **Workspace & Research** with a diff preview and a separate explicit approve-and-apply action. Edits are never written directly to your original Git checkout.
- Search source locally and request source-grounded Research Mode answers from Ollama. Research Mode does not run shell commands or modify files.
- Request AI-generated full-file suggestions; review them as drafts before previewing and approving any change.
- Save browser-local chat history across reloads (clear it in Settings).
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

The launcher builds the React frontend on first use, then serves the production build from the same FastAPI origin at **`http://127.0.0.1:8000`**. It may also start optional Ollama. KODE is usable without Ollama for local searching, editing, and analysis. The launcher supports a trusted single-user machine only, not a remote production deployment.

### Linux / macOS (development)

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[runtime,web,dev]'
npm ci --prefix frontend
npm run build --prefix frontend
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

CI checks the Python matrix on Ubuntu and Windows and independently builds the frontend on Node 22. Full React lint, browser end-to-end checks, and a clean release installation still require validation before v1.0 signoff.

## Safety and privacy

KODE is designed for **single-user loopback operation**. Its current web API has no authentication or user isolation; it must **never** be bound to `0.0.0.0` or exposed through a public tunnel. The web API rejects untrusted Host headers and cross-origin browser requests, but this is **not** a replacement for authentication. Uploaded project snapshots and test results are saved under `~/.kode/data` by default (override with `KODE_DATA_DIR`). Data from previous versions in the OS temporary `catch-web-v2` folder is **not migrated automatically**. Back up your data, stop all old KODE processes, and use `python tools/migrate_kode_workspace.py` to inspect a dry run, then `python tools/migrate_kode_workspace.py --apply` if the destination is empty. The legacy files are never deleted. Browser chat history is stored in your browser's local storage and can be cleared from Settings. Some testing actions execute untrusted project code inside Docker; Docker is not a perfect security boundary. AI prompts and selected project evidence are sent to the locally configured Ollama API. Review sensitive source before submitting it.

See [security boundaries](docs/security.md), [Workspace editor](docs/workspace-editor.md), [Research Mode](docs/research-mode.md), [known limitations](docs/limitations.md), and [release progress](docs/v1-release-progress.md).

## Project status and scope

The project retains the historical `catch` Python package and CLI alias for compatibility. Its current web UI still includes functionality developed under the CATCH name. These are not separate repositories to modify during installation.

- Current Python package version: **0.1.0 (alpha)**.
- Research Mode: **implemented on the v1 release branch, but final validation remains pending**.
- Public KODE v1.0 release: **not yet approved**.

Please report bugs via [GitHub Issues](https://github.com/ihabyehia-dev/KODE/issues) and follow [CONTRIBUTING.md](CONTRIBUTING.md) when contributing. Licensed under [MIT](LICENSE).
