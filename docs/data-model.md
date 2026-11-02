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
- `created_at`;
- `updated_at`.

## ProjectMembership

Connects a user to a project.

Fields:

- `id`;
- `project`;
- `user`;
- `is_active`;
- `joined_at`;
- `removed_at`.

The pair of `project` and `user` must be unique.

## Role and MembershipRole

Initial role codes:

- `project_admin`;
- `creator`;
- `executor`;
- `tester`;
- `observer`.

`MembershipRole` connects a membership to a role. This many-to-many design allows one participant to hold several roles in the same project.

Roles are fixed by the application in the MVP. Custom roles are deferred.

## ProjectInvitation

Fields:

- `id`;
- `project`;
- `user`;
- `invited_by`;
- selected roles;
- `expires_at`;
- `accepted_at`;
- `revoked_at`;
- `created_at`.

Invitations expire 3 days after creation, can be accepted only by the selected user, and are single-use.

The administrator enters an account code to resolve the user. The invitation stores the resulting user relation rather than relying on the code as a foreign key.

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
- `is_draft`;
- `published_at`, optional;
- `due_date`, optional;
- `created_at`;
- `updated_at`.

Drafts may omit assignments. A published task must have exactly one executor and one tester selected by the creator. The number of project members with executor or tester roles is not limited.

Assigned users must have active membership in the task's project and the corresponding role. These conditions must be validated before publication and reassignment.

Suggested priority values:

- low;
- medium;
- high;
- critical.

## TaskStatusHistory

Fields:

- `id`;
- `task`;
- `from_status`;
- `to_status`;
- `changed_by`;
- transition comment;
- `created_at`.

Status changes and history entries must be written in one database transaction.

## AuditEvent

Stores append-only records for important account and project changes other than task status transitions.

Fields:

- `id`;
- `event_type`;
- `project`, optional for account-only events;
- `actor`, optional for system actions;
- `affected_user`, optional;
- `target_type`;
- `target_id`;
- `changes`, containing only the non-sensitive values needed to explain the event;
- `created_at`.

Initial event types cover invitation creation, acceptance, and revocation; membership activation and removal; project role assignment and revocation; task assignment and reassignment; and comment moderation.

Audit events are created in the same transaction as the related change. They are never edited or deleted through the application. Passwords, password hashes, session data, file contents, and other secrets must not be stored in `changes`.

Users can query events where they are the affected user. Active project administrators can query events belonging to their project.

## Comment

Fields:

- `id`;
- `task`;
- `author`;
- `body`;
- `kind`, either user comment or status transition;
- `created_at`;
- `updated_at`;
- `deleted_at`, optional;
- `moderated_by`, optional.

The author must have active membership in the task's project when the comment is created.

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
- Validate that task assignments belong to the same project in application services.
- Validate that published tasks have both required assignments.

## Task visibility query rules

- Project administrators, creators, and observers see every task in their project.
- Executors see tasks filtered by `executor=user`.
- Testers see tasks filtered by `tester=user`.
- Users with multiple roles receive the union of those querysets without duplicates.
- Comment, attachment, and history queries inherit access through their related task.
