# Research Mode (Local-First)

**Status:** implemented on the v1 release branch; awaiting final cross-platform and browser validation.

1. Import a ZIP project under KODE Testing.
2. Open **Workspace & Research** and select the imported project.
3. Enter a search query and click **Search source** to read local code evidence without Ollama.
4. With a supported Ollama model installed, click **Ask local AI** to queue a source-grounded investigation. The app shows matching file paths and line excerpts along with the model's answer. Tasks can be cancelled.

Search is deterministic, read-only, bounded to 500 scanned source files and 2 MiB total UTF-8 content, and limited to 12 returned files. File excerpts include line numbers. It does **not** implement semantic embeddings or a persistent indexing system; unfamiliar identifiers may require targeted search wording. It excludes obvious sensitive file categories such as `.env*`, private keys, build artifacts and dependencies. Other source files can still contain secrets; **review projects before sending evidence to a local model**.

AI answers are probabilistic. Their prompt instructs models to cite source excerpts, distinguish uncertainty from evidence, and never execute code or change files. An answer's citations are **model-authored and must be verified** against the accompanying source evidence. All model requests use the existing local Ollama queue.

No external web research, remote providers, execution agents or autonomous file modifications are enabled.
