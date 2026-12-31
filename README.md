<div align="center">

# KODE

### Understand your code. Test your changes. Stay in control.

**A local-first developer workspace for code analysis, testing, and AI-assisted problem solving.**

KODE brings a Python CLI, a web-based project workspace, Docker-backed test execution, and an optional Ollama assistant into one workflow. Your projects stay on your machine, and proposed edits require your approval.

[Download v1.0.0](https://github.com/ihabyehia-dev/KODE/releases/tag/v1.0.0) · [Getting started](#quick-start) · [Features](#what-you-can-do) · [Security](#security-and-privacy) · [Documentation](#documentation)

</div>

> [!IMPORTANT]
> **Release status: [KODE v1.0.0 is published](https://github.com/ihabyehia-dev/KODE/releases/tag/v1.0.0).** The release workflow and packaged distribution checks passed. KODE remains a single-user, local-only application. **Never expose its unauthenticated web API to a network or public tunnel.**

## KODE in action

Two views of the local KODE workspace, captured from the running application.

| AI-assisted coding | Project testing |
| --- | --- |
| ![KODE AI Chat with a locally detected Ollama coding model](docs/images/kode-ai-chat.webp) | ![KODE Testing with an imported project and detected pytest framework](docs/images/kode-testing.webp) |

## Why KODE?

Moving between a terminal, test reports, source files, and an AI chat makes debugging harder than it needs to be. KODE puts those steps in one local workspace:

**Import a project -> inspect findings -> run supported checks -> investigate failures -> review a proposed fix -> explicitly approve changes.**

KODE can help you understand and verify changes, but it does not replace your judgment, your tests, or a code review.

## What you can do

| Capability | What KODE provides |
| --- | --- |
| **Project workspace** | Upload a ZIP or selected Python files and inspect the resulting project snapshot. |
| **Code analysis** | Explore static analysis findings and investigate source files locally. |
| **Tests and reports** | Run supported tests, coverage, and mutation checks with restricted Docker execution backends when the required images are available. Review logs and structured results, and download reports. |
| **AI chat (optional)** | Ask a locally configured Ollama model about code and failures. Requests are queued, pollable, and cancellable. |
| **Workspace editor** | Edit UTF-8 files in a project snapshot, review a diff, and explicitly approve changes before they are applied to the snapshot. |
| **Research Mode** | Search local source and request source-grounded explanations without giving the assistant shell-command or file-write access. |
| **AI-generated drafts** | Generate full-file suggestions and review them before previewing or approving an edit. Supported Python verification flows can check generated code; a passing check is not proof of correctness. |
| **CLI** | Access additional analysis and testing workflows using `kode` (with `catch` retained as a compatibility alias). |

**Important:** KODE does not automatically apply AI suggestions to your original Git checkout. Workspace edits affect KODE-managed snapshots only, after an explicit approval step.

## Quick start

### Requirements

- **Python 3.12 or 3.13** and Git.
- **Node.js and npm** (Node.js 22 is used in CI).
- **Windows PowerShell** for the included launcher.
- **Docker (optional for basic use):** Required only when using supported containerized testing or code-verification workflows, with the appropriate execution image available. Project browsing, static analysis, workspace editing, and ordinary AI chat do not require Docker.
- **Ollama (optional)**, with a locally installed compatible model, for AI features.

### Windows

Open PowerShell in a trusted clone of this repository:

```powershell
# Create a virtual environment (Python 3.12)
py -3.12 -m venv .venv

# Install KODE and development dependencies
.\.venv\Scripts\python.exe -m pip install -e ".[runtime,web,dev]"

# Install the locked frontend dependencies
npm.cmd ci --prefix frontend

# Start KODE
.\Start-KODE.ps1
```

If the `py` launcher is unavailable, use a Python 3.12 installation directly instead. For example, when Python was installed for your Windows user account:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
```

Adjust the path if Python is installed elsewhere. You can then continue with the remaining installation commands above.

The launcher builds the frontend when needed and serves the web interface from FastAPI:

**http://127.0.0.1:8000**

If PowerShell prevents the launcher from running, you can launch this trusted script for that invocation with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-KODE.ps1
```

Neither Ollama nor Docker is required for local source browsing, workspace editing, or static analysis. Ollama is needed for AI features; Docker is needed only for supported containerized execution and verification.

### Linux / macOS (development)

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[runtime,web,dev]'
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python -m uvicorn catch.web.app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The included PowerShell launcher is Windows-specific; this is a development startup path, not a supported public deployment configuration.

### CLI only

If you only want command-line analysis, install without the optional web dependencies and explore the commands:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\kode.exe --help
```

Once your virtual environment is activated, you can also run:

```text
kode analyze --help
```

The historical `catch` package and command remain for backward compatibility.

## How KODE handles changes

KODE deliberately separates **suggesting**, **reviewing**, and **applying** changes.

1. Upload a project to create a KODE-managed snapshot.
2. Analyze source or run a supported Docker-backed check.
3. Investigate results yourself or with optional Ollama assistance.
4. Review any generated full-file suggestion and its diff.
5. Approve an edit explicitly to change the **snapshot**, not the original checkout.

Research Mode is read-only: it searches source and provides answers but does not run shell commands or write project files.

## Development and quality checks

Run these from the repository root after installing the development dependencies:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
```

CI tests supported Python versions on Ubuntu and Windows and builds the frontend with Node.js 22. Before publishing v1.0.0, two independent Windows installations passed; browser startup, ZIP project import, file discovery, project-aware Ollama chat, and targeted security regressions were tested. The tagged GitHub release workflow successfully built and verified the distribution. These results are not a comprehensive security audit or proof that every Docker, model-download, or end-to-end workflow has been validated.

## Security and privacy

KODE is designed for **one trusted user on one local machine**.

- **Loopback only:** Keep the backend bound to `127.0.0.1`. It has no user authentication or tenant isolation. Host and origin checks do not make it safe to expose publicly.
- **Local project data:** Uploaded snapshots and test results are stored under `~/.kode/data` by default. Set `KODE_DATA_DIR` to use another location.
- **Explicit edits:** KODE modifies approved workspace snapshots, not your original Git checkout. Review every proposed change.
- **Container limitations:** Tests may execute untrusted project code inside Docker. Containerization reduces exposure but is not a perfect security boundary.
- **Local AI:** AI prompts and selected project evidence are sent to your configured Ollama API. Review sensitive content before submitting it.
- **Browser history:** Chat history is stored in browser local storage and can be cleared in Settings.

### Upgrading from an earlier workspace

Data in the legacy operating-system temporary `catch-web-v2` directory is **not automatically migrated**. Stop older KODE processes and back up both locations before starting a migration.

```powershell
# Preview the migration without changing files
.\.venv\Scripts\python.exe tools/migrate_kode_workspace.py

# Apply only after reviewing the dry run and confirming the destination is empty
.\.venv\Scripts\python.exe tools/migrate_kode_workspace.py --apply
```

The migration tool does not delete the legacy source files. See the [security documentation](docs/security.md) before working with untrusted repositories.

## Documentation

| Guide | Focus |
| --- | --- |
| [Development](docs/development.md) | Local setup, testing, and contributor checks |
| [Security boundaries](docs/security.md) | Trust model and operational restrictions |
| [Workspace editor](docs/workspace-editor.md) | Drafts, diffs, and approval flow |
| [Research Mode](docs/research-mode.md) | Local source search and grounded answers |
| [Known limitations](docs/limitations.md) | Current constraints and unsupported scenarios |
| [v1.0.0 release record](docs/v1-release-progress.md) | Published release, checks performed, and known gaps |

## Project status

**Current release: [KODE v1.0.0](https://github.com/ihabyehia-dev/KODE/releases/tag/v1.0.0), published December 31, 2026.** Download the release wheel or source archive from GitHub. The wheel is a Python package, **not** a standalone Windows installer. The historical `catch` Python package and CLI alias remain available for compatibility.

The next priorities are user feedback, documentation improvements, and targeted post-release fixes. Four known low-severity transitive KaTeX dependency advisories were accepted for v1.0.0 and will be reassessed in a future update. The release does not establish full Docker workflow verification or completion of model downloads. See the [v1.0.0 release record](docs/v1-release-progress.md) for the exact evidence and limitations.

## Contributing

Bug reports and focused contributions are welcome. Please open a [GitHub Issue](https://github.com/ihabyehia-dev/KODE/issues) and review [CONTRIBUTING.md](CONTRIBUTING.md) before submitting a pull request.

## License

KODE is released under the [MIT License](LICENSE).
