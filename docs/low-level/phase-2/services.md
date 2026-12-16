# Phase 2: Services

Service functions for Phase 2 in `comments/services.py`. The [Phase 1 conventions](../phase-1/services.md#conventions) apply. Storage rules are in [Architecture](../../architecture.md#file-storage-phase-2); limits and formats in [Data model](../../data-model.md#commentattachment-and-taskattachment-phase-2).

## Writes with files

`add_comment` and `add_task_attachments` validate every file, upload the files, then lock and write in one transaction, and delete the uploaded files when the write fails, so a failed write leaves no files in storage. Implemented in steps 2.3 and 2.4: `_store_then_write()` and `_lock_for_member_write()` in [comments/services.py](../../../comments/services.py); the lock order follows [Transactions and locking](../../architecture.md#transactions-and-locking).

## validate_upload(file) -> str and storage_key(task) -> str

Implemented in step 2.3: [comments/uploads.py](../../../comments/uploads.py). The checks follow [File storage](../../architecture.md#file-storage-phase-2); `ALLOWED_TYPES` maps each extension to its MIME type.

## add_comment(actor, task, body, files=()) -> Comment

Implemented in steps 2.2 and 2.3: [comments/services.py](../../../comments/services.py). Checks, locks, and errors are in its docstring; `can_comment(task)` is in [comments/access.py](../../../comments/access.py). The file names go to the `attachments` list of `comment.created`.

## add_task_attachments(actor, task, files) and remove_attachment(actor, attachment)

Implemented in step 2.4 and limited to drafts in step 2.5: [comments/services.py](../../../comments/services.py). Checks, locks, effects, and errors are in their docstrings; the access helpers are in [comments/access.py](../../../comments/access.py). With files, the task edit page passes the fields to `add_task_attachments`, which saves them with `update_task` in the same transaction, so an error saves neither. `add_task_attachments` records one `attachment.added` per file; `remove_attachment` records `attachment.removed` and deletes the file after the commit.

## attachment_url(attachment) -> str

Implemented in step 2.3: [comments/storage.py](../../../comments/storage.py).

## Selectors

Implemented in steps 2.2 to 2.4: [comments/selectors.py](../../../comments/selectors.py) has `task_comments(task)`, `task_attachments(task)`, and `project_attachment(user, project, kind, attachment_id, include_removed=False)`.
