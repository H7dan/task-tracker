# Phase 2: Models

Field types for Phase 2. Business rules are defined in [Data model](../../data-model.md#comment-phase-2) and [Roles and task workflow](../../roles-and-workflow.md); the storage design is in [Architecture](../../architecture.md#file-storage-phase-2). Conventions from [Phase 1 models](../phase-1/models.md) apply.

## comments.Comment

Implemented in step 2.2: [comments/models.py](../../../comments/models.py). Fields `task`, `author`, `body` (at most 10,000 characters, enforced by the form), and `created_at`; oldest first, indexed by `(task, created_at)`.

## comments.Attachment and comments.CommentAttachment

Implemented in step 2.3: [comments/models.py](../../../comments/models.py). The abstract `Attachment` holds the shared fields `storage_key` (unique), `original_filename`, `mime_type`, `size`, `uploaded_at`, `removed_at`, and `removed_by`, the property `is_removed`, and the check constraint `<model>_removed_fields_match`. `CommentAttachment` adds `comment` (`related_name="attachments"`), `kind = "comment"`, and `uploader`, the comment author; upload order.

## comments.TaskAttachment

Step 2.4. `Attachment` plus `task = ForeignKey("tasks.Task", PROTECT, related_name="attachments")` and `uploaded_by = ForeignKey(User, PROTECT, related_name="+")`; `kind = "task"`, and `uploader` returns `uploaded_by`. `Meta.ordering = ["uploaded_at", "pk"]`. Index: `(task, uploaded_at)`.

## audit.AuditEvent

`EventType` gets three values: `comment.created` in step 2.2 (implemented), `attachment.added` and `attachment.removed` in step 2.4. Changing choices creates a migration.

### Phase 2 event types

All three are task events and set `task`, so every member sees them in the audit log ([Audit log access](../../data-model.md#audit-log-access)).

| Code | Target | `affected_user` | `changes` |
|---|---|---|---|
| `comment.created` | comment | — | `attachments`: list of `original_filename` of the comment's files; never the body |
| `attachment.added` | task attachment | — | `filename`, `size`, `mime_type` |
| `attachment.removed` | comment or task attachment | uploader | `filename`, `size`, `mime_type`; `comment_id` for a comment attachment |

Comment attachments are recorded in `comment.created`, not as separate `attachment.added` events.
