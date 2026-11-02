# Data Model

## User

Use a custom Django user model from the beginning.

Fields:

- `id`;
- `username`, unique and used for login;
- `account_code`, unique and non-sequential;
- `first_name`;
- `last_name`;
- `is_active`;
- `is_staff`;
- `date_joined`;
- `last_login`;
- password hash and standard Django authentication fields.

Project roles must not be stored on the user because they differ between projects.

The account code is generated with a cryptographically secure random generator and displayed as `XXXXX-XXXXX`. It uses uppercase letters and digits without visually ambiguous characters. A database uniqueness constraint and generation retry handle collisions.

The code is safe to share and is used only to find an account for project invitations. It is not an authentication credential.

## Project

Fields:

- `id`;
- `name`;
- `description`;
- `is_active`;
- `created_by`;
- `owner`;
- `created_at`;
- `updated_at`.

`created_by` records the original creator and never changes. `owner` identifies the current owner. On project creation both fields reference the creator, who also receives an active membership and the `project_admin` role in the same transaction.

The owner must remain an active project member with the `project_admin` role. The owner cannot be removed or lose that role before ownership is transferred. Ownership transfer is deferred, but the separate field allows it to be added without changing the project model.

## ProjectMembership

Represents a user's current participation in a project. This is the project participant table; profile and authentication data remain on `User`.

Fields:

- `id`;
- `project`;
- `user`;
- `is_active`;
- `activated_at`;
- `removed_at`.

The pair of `project` and `user` must be unique. Accepting an invitation creates or reactivates the membership. Removing a participant marks it inactive and removes its role assignments. Previous activation, removal, and role changes remain available through `AuditEvent`.

## MembershipRole

Connects an active project membership to one fixed role.

Fields:

- `id`;
- `membership`;
- `role`.

Initial role codes:

- `project_admin`;
- `manager`;
- `executor`;
- `tester`;
- `observer`.

The pair of `membership` and `role` must be unique. The `role` field uses application-defined choices; a separate `Role` table is not required in the MVP. One membership may have several role rows.

## ProjectInvitation

Fields:

- `id`;
- `project`;
- `user`;
- `invited_by`;
- `expires_at`;
- `accepted_at`;
- `revoked_at`;
- `created_at`.

Invitations expire 3 days after creation, can be accepted only by the selected user, and are single-use.

The administrator enters an account code to resolve the user. The invitation stores the resulting user relation rather than relying on the code as a foreign key. Acceptance creates or activates a membership without roles; a project administrator assigns roles afterward.

## Task

Fields:

- `id`;
- `project`;
- `title`;
- `description`;
- `status`;
- `priority`;
- `created_by`;
- `executor`, optional;
- `tester`, optional;
- `published_at`, optional;
- `due_date`, optional;
- `created_at`;
- `updated_at`.

`published_at` being empty means the task is a draft. Drafts may omit assignments. A published task must have exactly one executor and one tester selected by a manager. The number of project members with executor or tester roles is not limited.

Assigned users must have active membership in the task's project and the corresponding role. These conditions must be validated before publication and reassignment.

Suggested priority values:

- low;
- medium;
- high;
- critical.

## AuditEvent

Stores the append-only audit log for important changes inside a project.

Fields:

- `id`;
- `event_type`;
- `project`;
- `task`, optional;
- `actor`, optional for system actions;
- `affected_user`, optional;
- `target_type`;
- `target_id`;
- `changes`, containing only the non-sensitive values needed to explain the event;
- `created_at`.

Initial event types cover:

- project creation and settings changes;
- invitation creation, acceptance, and revocation;
- membership activation and removal;
- project role assignment and revocation;
- task creation, editing, and publication;
- task assignment and reassignment;
- task status changes;
- comment creation, editing, and moderation;
- attachment addition and removal.

`task` defines the task-level visibility boundary for task, comment, and attachment events. `target_type` and `target_id` identify the object changed by the event.

For a task status change, `changes` contains `from_status`, `to_status`, and the immutable transition comment. These events form the task's status history, so a separate `TaskStatusHistory` table is not required.

Each event type defines its allowed target and `changes` fields in application code. Every event requires `project`; task, comment, and attachment events also require `task`.

Audit events are created in the same transaction as the related change. They are never edited or deleted through the application. Passwords, password hashes, session data, file contents, and other secrets must not be stored in `changes`.

The project audit log is available only to active project members. Project administrators can query every project event. Other members can query events for tasks they can view and events where they are `affected_user`.

## Comment

Fields:

- `id`;
- `task`;
- `author`;
- `body`;
- `created_at`;
- `updated_at`;
- `deleted_at`, optional;
- `moderated_by`, optional.

The author must have active membership in the task's project when the comment is created.

Status transition comments are stored only in the corresponding `AuditEvent`; they are not duplicated as editable comments.

## CommentAttachment

Fields:

- `id`;
- `comment`;
- storage key;
- original filename;
- MIME type;
- file size;
- `uploaded_at`.

Files should be stored outside PostgreSQL. The database stores only metadata and the storage key.

A comment can have at most 5 attachments. This limit must be validated in the application service.

Each screenshot is limited to 10 MB.

## TaskAttachment

Stores an image or document attached directly to a task.

Fields:

- `id`;
- `task`;
- `uploaded_by`;
- storage key;
- original filename;
- MIME type;
- file size;
- `uploaded_at`.

Allowed formats are JPEG, JPG, PNG, WebP, GIF, PDF, TXT, DOC, DOCX, XLS, XLSX, PPT, and PPTX. Executables, scripts, archives, macro-enabled Office files, and unknown formats are rejected. Each file is limited to 10 MB.

## Recommended database constraints and indexes

- Unique user login.
- Unique account code.
- Unique project membership per user and project.
- Unique role assignment per membership and role.
- Index tasks by project and status.
- Index tasks by executor and status.
- Index tasks by tester and status.
- Index comments by task and creation date.
- Index task attachments by task and upload date.
- Index audit events by affected user and creation date.
- Index audit events by project, event type, and creation date.
- Index audit events by task and creation date.
- Index audit events by target type, target ID, and creation date.
- Validate that the project owner has an active membership with the project-administrator role.
- Validate that task assignments belong to the same project in application services.
- Validate that published tasks have both required assignments.

## Task visibility query rules

- Project administrators, managers, and observers see every task in their project.
- Executors see tasks filtered by `executor=user`.
- Testers see tasks filtered by `tester=user`.
- Users with multiple roles receive the union of those querysets without duplicates.
- Comment, attachment, and task-history queries inherit access through their related task.
