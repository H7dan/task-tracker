# Phase 2: Services

Service functions for Phase 2 in `comments/services.py`. The [Phase 1 conventions](../phase-1/services.md#conventions) apply. Storage rules are in [Architecture](../../architecture.md#file-storage-phase-2); limits and formats in [Data model](../../data-model.md#commentattachment-and-taskattachment-phase-2).

## Writes with files

`add_comment` and `add_task_attachments` share one order, so a failed write leaves no files in storage. `add_comment` implements it in step 2.3; `add_task_attachments` reuses its parts, including `delete_files()`:

1. Run the checks that need no database, such as the number of files, and validate every file with `validate_upload()`; nothing is stored yet.
2. Upload the files under new storage keys.
3. In `transaction.atomic()`: lock the project, then the task, run the checks, create the rows, record the audit events.
4. If step 2 or 3 raises, delete the uploaded keys and raise again.

The checks in step 3 run under the project and task locks ([Transactions and locking](../../architecture.md#transactions-and-locking)), so a concurrent transition to `Closed`, project closing, or the actor's removal cannot slip between check and write. A user who is not an active member gets `PermissionDenied`; a closed project or `Closed` task gets `ValidationError`.

## validate_upload(file) -> str and storage_key(task) -> str

Implemented in step 2.3: [comments/uploads.py](../../../comments/uploads.py). The checks follow [File storage](../../architecture.md#file-storage-phase-2); `ALLOWED_TYPES` maps each extension to its MIME type.

## add_comment(actor, task, body, files=()) -> Comment

Implemented in steps 2.2 and 2.3: [comments/services.py](../../../comments/services.py). Checks, locks, and errors are in its docstring; `can_comment(task)` is in [comments/access.py](../../../comments/access.py). The file names go to the `attachments` list of `comment.created`.

## add_task_attachments(actor, task, files) -> list[TaskAttachment]

Step 2.4.

- Checks: active membership; `can_comment(task)`; 1 to 5 files.
- Effects: creates one `TaskAttachment` per file with `uploaded_by=actor`.
- Audit: one `attachment.added` per file.

## remove_attachment(actor, attachment) -> None

Step 2.4. Works for both attachment models.

- Lock: the project, then the attachment row.
- Checks: `attachment.remove` via `require_permission`; `ensure_project_writable`; the task is not `Closed`; the attachment is not removed yet.
- Effects: sets `removed_at` and `removed_by`; deletes the file from storage in `transaction.on_commit()`. A failed deletion is logged and does not fail the request.
- Audit: `attachment.removed`.

## attachment_url(attachment) -> str

Implemented in step 2.3: [comments/storage.py](../../../comments/storage.py).

## Selectors

`comments/selectors.py`, step 2.2 to 2.4:

| Name | Purpose |
|---|---|
| `task_comments(task)` | Implemented: the task's comments with their authors and files, oldest first, in two queries |
| `task_attachments(task)` | The task's attachments with their uploaders, in upload order |
| `project_attachment(user, project, kind, attachment_id)` | Implemented for `kind="comment"`; step 2.4 adds `task`. The attachment of the given kind in this project for an active member, otherwise 404 |
