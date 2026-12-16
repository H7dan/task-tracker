# Phase 2: Services

Service functions for Phase 2 in `comments/services.py`. The [Phase 1 conventions](../phase-1/services.md#conventions) apply. Storage rules are in [Architecture](../../architecture.md#file-storage-phase-2); limits and formats in [Data model](../../data-model.md#commentattachment-and-taskattachment-phase-2).

## Writes with files

`add_comment` and `add_task_attachments` share one order, so a failed write leaves no files in storage:

1. Validate every file with `validate_upload()`; nothing is stored yet.
2. Upload the files under new storage keys.
3. In `transaction.atomic()`: lock the task, run the checks, create the rows, record the audit events.
4. If step 2 or 3 raises, delete the uploaded keys and raise again.

The checks in step 3 run under the task lock, so a concurrent transition to `Closed` or project closing cannot slip between check and write. A user who is not an active member gets `PermissionDenied`; a closed project or `Closed` task gets `ValidationError`.

## validate_upload(file) -> str

Step 2.3, in `comments/uploads.py`. Returns the confirmed MIME type or raises `ValidationError` naming the file.

Checks, in order:

1. Size is at most 10 MB and greater than zero.
2. The extension, in lower case, is in `ALLOWED_TYPES`, a mapping from extension to the allowed MIME types. Anything else, including a missing extension, is rejected.
3. The browser's declared content type is one of the allowed types for the extension.
4. The type detected from the content with `filetype` matches the extension. For `txt`, the content must decode as UTF-8 and contain no null bytes.
5. For `docx`, `xlsx`, and `pptx`, the ZIP archive contains no `vbaProject.bin`.

`storage_key(task) -> str` in the same module builds the [storage key](../../architecture.md#file-storage-phase-2).

## add_comment(actor, task, body, files=()) -> Comment

Step 2.2 for text, step 2.3 for files.

- Checks: active membership; `can_comment(task)`; `body` is not empty after stripping, or `files` is not empty; at most 5 files.
- Effects: creates the `Comment` and one `CommentAttachment` per file.
- Audit: `comment.created`.

## add_task_attachments(actor, task, files) -> list[TaskAttachment]

Step 2.4.

- Checks: active membership; `can_comment(task)`; 1 to 5 files.
- Effects: creates one `TaskAttachment` per file with `uploaded_by=actor`.
- Audit: one `attachment.added` per file.

## remove_attachment(actor, attachment) -> None

Step 2.4. Works for both attachment models.

- Lock: the attachment row.
- Checks: `attachment.remove` via `require_permission`; `ensure_project_writable`; the task is not `Closed`; the attachment is not removed yet.
- Effects: sets `removed_at` and `removed_by`; deletes the file from storage in `transaction.on_commit()`. A failed deletion is logged and does not fail the request.
- Audit: `attachment.removed`.

## attachment_url(attachment) -> str

Step 2.3, in `comments/storage.py`. Not a write, so no transaction. Returns a presigned URL from the storage's `url()` with `ResponseContentType` set to `mime_type` and `ResponseContentDisposition` set to `inline` for images and PDF, otherwise `attachment` with the original filename. The view checks membership and that the attachment is not removed before calling it.

## Selectors

`comments/selectors.py`, step 2.2 to 2.4:

| Name | Purpose |
|---|---|
| `task_comments(task)` | The task's comments with their authors and attachments, oldest first, in a fixed number of queries |
| `task_attachments(task)` | The task's attachments with their uploaders, in upload order |
| `project_attachment(user, project, kind, attachment_id)` | The attachment of the given kind in this project for an active member, otherwise 404 |
