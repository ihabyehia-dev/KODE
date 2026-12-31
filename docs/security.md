# Security

KODE v1.0.0 is a published, single-user, local-first application. Its legacy `catch` Python package and CLI remain for compatibility. KODE includes a non-executing static analysis path, optional explicitly authorized test execution, a local web workspace, and advisory Ollama integration. These features have **different trust boundaries**; publishing v1.0.0 does not imply a comprehensive security audit or safe public-network deployment. Historical phase/module names below describe implementation details, not unreleased milestones.

## Web workspace and localhost boundary

- **Do not expose the FastAPI server publicly.** Bind it to `127.0.0.1`; there is no user login, authentication, or multi-user isolation. Host and origin validation do not make an exposed server safe. Do not publish it through a LAN interface, reverse proxy, or tunnel.
- Project ZIPs and uploaded files are treated as untrusted input and stored as KODE-managed snapshots under `~/.kode/data` by default (or `KODE_DATA_DIR`). Review inputs and keep sensitive content out of snapshots.
- Workspace editor changes require explicit approval and affect KODE-managed snapshots, not the original Git checkout. Generated AI suggestions are untrusted and must be reviewed before approval.
- Browser chat history uses local storage. The selected prompts and source evidence are sent to the configured Ollama endpoint; use loopback for a local deployment and review sensitive material before submitting it.
- Docker-backed and trusted-local execution paths remain separate. Neither Docker restrictions nor a successful test result proves malicious code is harmless.

## Static analysis: implemented controls

Lens reads regular Python source as data, decodes it and builds AST facts. It does not deliberately import, evaluate or execute the target repository. A synthetic marker-file regression test verifies the non-execution behavior.

- Discovery avoids symlinks and reparse points below the root. Reads check path identity, reject non-regular files and use no-follow and nonblocking open flags when available.
- The default per-file limit is 2 MiB; bounded reads allow one extra byte to detect oversized input.
- File diagnostics avoid embedding absolute operating-system paths or raw source. Terminal reports escape control characters; JSON escapes non-ASCII characters while retaining decoded values.
- The static metrics path uses the same bounded source reader as analysis. Complexity and exception metrics are syntactic heuristics, not execution or safety guarantees.

## Static analysis: remaining limits

- Use a trusted KODE installation and working directory, passing the repository path as data to the installed `kode` CLI (`catch` is still supported as a compatibility alias). For legacy Python module invocation, use `python -I -m catch` from a trusted environment. Python startup/imports may otherwise be influenced by the environment.
- Analyze stable checkouts. Path-based checks cannot eliminate filesystem races, hardlinks, bind mounts or hostile concurrent modifications. Lens is not a filesystem sandbox.
- See [discovery policy](lens-discovery.md) for entry limits. Repository-wide file-count, source-byte, AST-node and elapsed-time budgets are available in the opt-in `--format budget` analysis report. They are best effort, not a hard timeout or memory limit. Static metrics do not provide global time, memory or aggregate-byte caps. Large trees or pathological syntax may exhaust process resources; this is not guaranteed recoverable.
- Reports contain filenames and symbol names that may disclose secrets. There is no comprehensive secret detection or redaction. Trust cache contents and treat reports as potentially sensitive.
- Static facts are not proof of program correctness. Lens analysis and metrics do not run tests.

See [resource budgets](resource-budgets.md) and [control-flow metrics](lens-control-flow.md).

## Runtime: execution trust boundaries

The runtime provides versioned execution contracts and separate backends.

| Boundary | Restricted Docker backend | Trusted local backend |
| --- | --- | --- |
| Authorization | Explicitly allowlisted prebuilt image | Explicit local trust required |
| Network | Disabled during execution | Host network; not isolated |
| Privilege | Non-root container execution | Host process privileges |
| Workspace | Bounded private snapshot, read-only during execution | Host execution; not a sandbox |
| Limits | CPU, memory, process-count and execution-time restrictions | Runtime execution controls do not constitute host isolation |
| Dependencies | Prepared before execution; no automatic installation | Preinstalled in the selected interpreter/environment |

Docker uses a read-only root filesystem and workspace, with runtime cleanup controls. The dedicated image tag is allowlisted but is not a cryptographic digest pin: review the base image and image build before use. Building an image may need network access; test execution does not.

The pytest adapter and Scope retain the selected backend's restrictions. The end-to-end pipeline performs non-executing analysis before the instrumented test run. Local execution must never be treated as isolated just because it uses the CATCH CLI.

See [Docker pytest integration](pytest-docker.md), [Scope](scope.md) and the [pipeline contract](end-to-end.md).

## Execution and reporting limitations

- Docker restrictions and timeouts reduce risk but do not guarantee that adversarial code is contained. Evaluate your Docker host, image provenance, runtime configuration and environment before running untrusted projects; use separate constrained infrastructure when necessary.
- Target code can cause side effects, particularly on the host under trusted local execution.
- Dependencies must be available in the selected environment; do not automatically install arbitrary packages or allow arbitrary images to make a test succeed.
- Output truncation, timeouts and infrastructure failures can make structured results incomplete. Test outcomes and coverage are separate signals.
- Test-generated reports are untrusted data. A SHA-256 Lens envelope identifies its canonical JSON analysis report, not the entire repository or an authenticated execution result.
- Snapshot credential/secret exclusions are filename-based defense in depth. Renamed, encoded, inline or otherwise unusual secret files may still be copied; exclude or sanitize sensitive workspace content before executing untrusted tests. Local execution has access to the host filesystem outside the snapshot.
- Forge's pinned-directory and post-write checks narrow concurrent filesystem race windows, but they are not a complete defense against a hostile process with the same or higher privileges, kernel/filesystem bugs or non-cooperating network/shared filesystems. Windows no-clobber and overwrite backup safety require hard-link support on the destination volume; when unavailable, writes fail safely.

## Additional analysis, generation, and AI security controls

### Static analysis and Forge

- Lens reads regular Python source files, decodes them and constructs ASTs. It
  does not deliberately import, evaluate or execute the analyzed repository.
  A synthetic marker-file test verifies no-execution behavior.
- Discovery skips symlinks and reparse points; reads recheck path identity,
  reject non-regular files, use no-follow and nonblocking open flags where
  available, and read at most the configured byte limit plus one byte. The
  default limit is 2 MiB. File errors use generic messages instead of embedding
  absolute OS paths or raw source. Terminal text escapes control characters.
  JSON escapes non-ASCII characters and preserves decoded strings.
- Forge candidate generation parses bounded source statically with a restricted
  pure-body interpreter and never executes inspected repository modules. Its
  outputs are review-required candidates labelled by derivation kind. Writing
  is opt-in (`--write`), restricted to `tests/generated/`, path-validated,
  collision-checked, symlink/reparse-checked and atomic. The destination parent
  chain is pinned during writing (POSIX directory fds using `O_NOFOLLOW` and
  `O_DIRECTORY` with handle-relative mkdir/open/stat/link/replace/unlink;
  Windows Win32 directory handles opened without `FILE_SHARE_DELETE` that reject
  symbolic links, junctions and other reparse points). Path identity is checked
  before and after commit; new files use no-clobber hard links from a private
  temporary file, and explicit overwrite replaces a regular file only after a
  backup link is created so failed post-write checks can restore the original.
  If backup or safe commit cannot be completed, the write fails without
  overwriting the existing file. `--validate` only runs through the existing
  Runtime backend (local requires `--trust-local`).

### Runtime, Scope and Mutator

- Runtime has no third-party runtime dependency and does not install packages
  at execution time. `LocalBackend` executes trusted project code on the host
  and requires explicit `--trust-local`/`trusted_local=True`; it is **not a
  sandbox**. `DockerBackend` retains existing container restrictions when a
  Docker engine and restricted image are available.
- Workspace snapshots skip symlinks and Windows junctions/reparse points and
  exclude common credential and secret paths by filename/directory, including
  `.env*`, `.envrc`, `.flaskenv`, `.pypirc`, `.npmrc`, `.yarnrc.yml`, `.netrc`,
  `.git-credentials`, `.pgpass`, `.my.cnf`, `.vault-token`, `.ssh`, `.aws`,
  `.docker`, `.gnupg`, `.kube`, `.azure`, `.gcloud`, `.terraform.d`, private
  key/keystore/archive suffixes (`.pem`, `.key`, `.p12`, `.pfx`, `.p8`, `.ppk`,
  `.jks`, `.keystore`, `.kdbx`), SSH private key names (`id_rsa`, `id_dsa`,
  `id_ecdsa`, `id_ed25519`), Terraform state/vars, and credential/secret-like
  data filenames such as `credentials.json`, `service-account.json` and
  `secrets.yaml`. Python source, test and ordinary configuration files are
  preserved. Snapshot entry and byte budgets still apply to copied content.
- Scope runs instrumented pytest through the selected Runtime backend and
  returns bounded structured results; incomplete execution never becomes a
  passing report.
- Mutator mutates real ASTs only in disposable workspace snapshots, validates
  syntax and semantic AST change before evaluation, bounds collected sites and
  budgets, hash-checks original source files before/after and reports cleanup.
  Mutant outcomes are separated precisely; invalid/timed-out/error/unsupported
  mutants are excluded from the score denominator rather than counted as killed.

### Sentinel and reporting

- Sentinel only parses bounded already-collected text; it does not import or
  execute the tested project. Reports separate observed facts from inferred
  explanations, sanitize control characters, bound message/frame/item sizes and
  reject malformed, oversized or symlinked saved reports.
- Report HTML escapes every untrusted value, is standalone and script-free (no
  script tags, forms or iframes), bounds embedded data previews, and never
  converts missing data into a passing value. Report writes are atomic and
  refuse symlinks, directories and oversized output; reads reject missing,
  symlinked, oversized, malformed or wrong-schema files.
- CLI text output escapes control characters from untrusted paths/messages;
  JSON uses explicit sorted deterministic keys.

### Intelligence (optional AI)

- Provider access is optional and isolated behind `AIProvider`.
  `OllamaProvider` defaults to loopback (`127.0.0.1`, `localhost`, `::1`) and
  rejects non-loopback hosts unless `allow_remote=True`; credentials, queries
  and fragments in host URLs are rejected. Redirects are not followed, response
  size is capped at 1 MiB and timeout must be in `(0, 300]`.
- Source code is transmitted only with explicit `transmit_source=True` or
  `--allow-source-transmission`. Context and source are bounded and heuristically
  redacted before prompt construction. Prompt delimiters are not a security
  boundary.
- Model output is untrusted data: strict JSON extraction, strict per-task schema
  validation, bounded string/list sizes, no tool execution, no file writes and
  no automatic application. Results carry `status="unverified-suggestion"` and
  `verified=False`; Verify's AI stage is advisory and never changes overall
  status.

## Future hardening

Independent security review, stronger release provenance, and reproducible dependency management remain future work. The v1.0.0 release accepted four low-severity advisories affecting transitive KaTeX packages; review dependency updates for a later release rather than assuming the advisories are resolved. Repository text, issues, generated code, and execution output remain untrusted data. Maintain constrained tool access, reviewable changes, and safeguards against secret disclosure; prompt delimiters are not a security boundary.

Report vulnerabilities privately through the [KODE GitHub Security page](https://github.com/ihabyehia-dev/KODE/security) when a private reporting channel is available. Do not publish exploit details, credentials, or sensitive reports in public issues.
