# KODE Workspace — Safe Editing

**Status:** implemented on the v1 release branch; awaiting complete release acceptance.

KODE edits **imported project snapshots**, never your original checkout. Import a ZIP in KODE Testing, open **Workspace & Research**, select a project and source file, then type in the editor.

## Review and apply

1. Open an existing UTF-8 file or enter a relative path and choose **New file**.
2. Modify the text in the editor.
3. Click **Preview changes**. KODE compares the file's SHA-256 hash against the revision you opened and generates a unified diff without modifying the project.
4. Review the complete diff, then click **Approve & apply** or **Reject**.
5. Applying uses the existing private candidate-copy, re-analysis and rollback machinery. Previous test results are invalidated after changes.

Previews are **single-use** and expire after ten minutes or backend restart. Changes to source after a preview cause `409 Conflict` and must be re-reviewed. The editor rejects files above 512 KiB, non-UTF-8/binary files, unreviewably large diffs, path traversal, and symlink/junction trees. KODE does not execute newly written files.

## AI suggestions

With Ollama connected, an existing source file can be submitted for an AI-generated full-file suggestion. The model's response is **never applied automatically**. Select **Use as editable draft**, inspect the generated code, preview the diff and approve the change. Suggested code is untrusted. You are responsible for reviewing security and correctness.

## Limitations

- No direct editing of arbitrary host paths or native Git staging/committing.
- Entire UTF-8 files are edited rather than incremental LSP/IDE operations.
- Changes to project snapshots do not automatically synchronize with the original repository.
- Changes are coordinated in the single-server process; multi-worker or network sharing is unsupported.
