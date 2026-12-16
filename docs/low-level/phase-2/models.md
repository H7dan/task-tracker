# Phase 2: Models

Field types for Phase 2. Business rules are defined in [Data model](../../data-model.md#comment-phase-2) and [Roles and task workflow](../../roles-and-workflow.md); the storage design is in [Architecture](../../architecture.md#file-storage-phase-2). Conventions from [Phase 1 models](../phase-1/models.md) apply.

## comments.Comment

Step 2.2.

| Field | Type |
|---|---|
| `task` | `ForeignKey("tasks.Task", PROTECT, related_name="comments")` |
| `author` | `ForeignKey(User, PROTECT, related_name="+")` |
| `body` | `TextField(max_length=10_000, blank=True)`; the form enforces the length, the service the "empty only with attachments" rule |
| `created_at` | `DateTimeField(auto_now_add=True)` |

`Meta.ordering = ["created_at", "pk"]`. Index: `(task, created_at)`.

## comments.Attachment (abstract)

Step 2.3. Shared fields of both attachment models; an abstract model has no table of its own.

| Field | Type |
|---|---|
| `storage_key` | `CharField(max_length=255, unique=True)`, the [key format](../../architecture.md#file-storage-phase-2) |
| `original_filename` | `CharField(max_length=255)`, the uploaded name without its path |
| `mime_type` | `CharField(max_length=100)`, the type confirmed by validation |
| `size` | `PositiveIntegerField()`, bytes |
| `uploaded_at` | `DateTimeField(auto_now_add=True)` |
| `removed_at` | `DateTimeField(null=True, blank=True)` |
| `removed_by` | `ForeignKey(User, PROTECT, null=True, blank=True, related_name="+")` |

Properties: `is_removed`; `uploader`, the comment author or `uploaded_by`; `kind`, `comment` or `task`, used in file URLs.

Each concrete model has the check constraint `<model>_removed_fields_match`: `removed_at` and `removed_by` are both null or both set.

## comments.CommentAttachment

Step 2.3. `Attachment` plus `comment = ForeignKey(Comment, PROTECT, related_name="attachments")`. `Meta.ordering = ["pk"]`, the upload order.

## comments.TaskAttachment

Step 2.4. `Attachment` plus `task = ForeignKey("tasks.Task", PROTECT, related_name="attachments")` and `uploaded_by = ForeignKey(User, PROTECT, related_name="+")`. `Meta.ordering = ["uploaded_at", "pk"]`. Index: `(task, uploaded_at)`.

## audit.AuditEvent

`EventType` gets three values: `comment.created` in step 2.2, `attachment.added` and `attachment.removed` in step 2.4. Changing choices creates a migration.

### Phase 2 event types

All three are task events and set `task`, so every member sees them in the audit log ([Audit log access](../../data-model.md#audit-log-access)).

| Code | Target | `affected_user` | `changes` |
|---|---|---|---|
| `comment.created` | comment | — | `attachments`: list of `original_filename` of the comment's files; never the body |
| `attachment.added` | task attachment | — | `filename`, `size`, `mime_type` |
| `attachment.removed` | comment or task attachment | uploader | `filename`, `size`, `mime_type`; `comment_id` for a comment attachment |

Comment attachments are recorded in `comment.created`, not as separate `attachment.added` events.
