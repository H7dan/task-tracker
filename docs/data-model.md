# Data Model

This document is the single source of truth for entities, fields, database constraints, indexes, and the audit event catalog. Permissions and workflow behavior are defined in [Roles and task workflow](roles-and-workflow.md).

Phase-specific Django field types are defined in the low-level documentation, for example [Phase 1 models](low-level/phase-1/models.md).

## User

A custom Django user model is used from the first migration.

Fields:

- `id`;
- `username`, unique ignoring letter case (`Alice` and `alice` cannot both exist), used for sign-in;
- `email`, optional and not unique; several accounts may share one address;
- `email_verified_at`, optional; set when the current `email` is confirmed;
- `account_code`, unique and non-sequential;
- `first_name`, optional; empty for a new account;
- `last_name`, optional;
- `is_active`, `is_staff`, `is_superuser`;
- `date_joined`, `last_login`;
- password hash and standard Django authentication fields.

A user registers with a login and password only and can sign in immediately. The profile asks the user to add an email. Changing the email clears `email_verified_at` until the new address is confirmed. Only a verified email receives password-reset links and notifications. Project roles are never stored on the user because they differ between projects.

The account code is generated with a cryptographically secure random generator and has 10 characters with no separator. It uses uppercase letters and digits without visually ambiguous characters. A uniqueness constraint and generation retry handle collisions. The code is a public identifier used only to find an account for invitations and is never accepted as authentication.

## Company (Phase 3)

Fields:

- `id`;
- `name`;
- `description`;
- `created_by`;
- `owner`;
- `closed_at`, optional; the company is closed while it is set;
- `created_at`, `updated_at`.

The creator becomes the initial owner, an active member, and a company administrator in the same transaction.

## CompanyMembership (Phase 3)

Fields:

- `id`;
- `company`;
- `user`;
- `role`: `company_admin` or `employee`;
- `is_active`;
- `joined_at`;
- `left_at`, optional.

The pair of `company` and `user` is unique, so a previous membership is reactivated rather than duplicated. At most one active membership exists per user.

`joined_at` records the first join. Deactivation sets `is_active` to false and `left_at` to the current time. Reactivation keeps `joined_at`, sets `is_active` to true, and clears `left_at`; the reactivation time is available through `AuditEvent`.

## CompanyInvitation (Phase 3)

Fields:

- `id`;
- `company`;
- `user`;
- `invited_by`;
- `created_at`;
- `expires_at`, 3 days after creation;
- `accepted_at`, optional;
- `revoked_at`, optional.

An invitation is **open** while `accepted_at` and `revoked_at` are both empty, and **pending** while it is open and not expired. Only one open invitation may exist per company and user; the invitation service revokes an expired open invitation before creating a new one.

Acceptance creates or reactivates a company membership with the `employee` role, fails if the user already has an active company membership, and revokes the user's other pending company invitations in the same transaction.

## Project

Fields:

- `id`;
- `company`, optional (Phase 3); empty for personal projects;
- `name`;
- `description`;
- `created_by`, never changes;
- `owner`, the current owner;
- `closed_at`, optional; the project is closed while it is set;
- `created_at`, `updated_at`.

On creation both `created_by` and `owner` reference the creator, who receives an active membership with the roles defined in [Roles and task workflow](roles-and-workflow.md#role-model).

A company project can be created only by the company owner or an active company administrator. Selected employees receive explicit project memberships; unselected employees have no access.

## ProjectMembership

Fields:

- `id`;
- `project`;
- `user`;
- `number`, the member number in the project;
- `status`: `active`, `removed`, or `frozen` (Phase 3);
- `activated_at`, the most recent activation;
- `removed_at`, optional;
- `frozen_at`, optional (Phase 3).

The pair of `project` and `user` is unique. Accepting an invitation creates a membership or reactivates a `removed` one without roles; a `frozen` membership can be reactivated only by a project administrator.

Member numbers are given in order of joining, starting from 1 for the creator. A reactivated membership keeps its number, and a number is never reused, because memberships are never deleted. The pair of `project` and `number` is unique. The number is used to [show members](requirements.md#users-and-accounts) without a name.

Timestamp lifecycle:

- activation sets `status` to `active`, sets `activated_at`, and clears `removed_at` and `frozen_at`;
- removal sets `status` to `removed`, sets `removed_at`, clears `frozen_at`, and deletes role assignments;
- freezing sets `status` to `frozen`, sets `frozen_at`, and clears `removed_at`.

The full lifecycle history is available through `AuditEvent`.

## MembershipRole

Connects a project membership to one fixed role from [the role model](roles-and-workflow.md#role-model). One membership may have several role rows. The pair of `membership` and `role` is unique. Roles use application-defined choices; there is no `Role` table.

## ProjectInvitation

Fields:

- `id`;
- `project`;
- `user`;
- `invited_by`;
- `created_at`;
- `expires_at`, 3 days after creation;
- `accepted_at`, optional;
- `revoked_at`, optional.

The administrator enters an account code; the invitation stores the resolved user. Open and pending invitations are defined as for `CompanyInvitation`. Only one open invitation may exist per project and user; the invitation service revokes an expired open invitation before creating a new one and records it as an invitation revocation.

The uniqueness rule uses only stored values because a database index cannot depend on the current time.

## Task

Fields:

- `id`;
- `project`;
- `title`, optional;
- `description`, optional;
- `status`;
- `priority`: `low`, `medium` (default), `high`, or `critical`;
- `created_by`;
- `assignee`, optional;
- `developer`, optional;
- `tester`, optional;
- `due_date`, optional;
- `assigned_at`, the time `assignee` last changed, including entering a pool; set on creation;
- `created_at`, `updated_at`.

New tasks start in `Draft` with `medium` priority and the creator as `assignee`.

`assignee` deliberately repeats `developer` or `tester` during work phases. It gives one indexed column for "who acts next" across all statuses, including `Draft`. Services keep it consistent and database check constraints enforce the relation. The rules are defined in [Assignment rules](roles-and-workflow.md#assignment-rules).

Tasks are never physically deleted; unnecessary tasks are closed.

## AuditEvent

Append-only record of an important change.

Fields:

- `id`;
- `event_type`;
- `company`, optional (Phase 3);
- `project`, optional;
- `task`, optional;
- `actor`, optional for system actions;
- `affected_user`, optional;
- `target_type`;
- `target_id`;
- `changes`, the non-sensitive values that explain the event;
- `created_at`.

Every event belongs to exactly one scope: `company` or `project`. Task, comment, and attachment events require both `project` and `task`. For a status change, `changes` contains `from_status`, `to_status`, and the transition comment; these events are the task history, so there is no separate history table.

Events are created in the same transaction as the change and are never edited or deleted. `changes` never contains passwords, password hashes, session data, file contents, or other secrets.

### Event catalog

Company scope (Phase 3):

- company creation and settings changes;
- company closing and reopening;
- company ownership transfer;
- company invitation creation, acceptance, and revocation;
- company membership joining, removal, leaving, and administrator-role changes.

Project scope:

- project creation and settings changes;
- project closing and reopening;
- project ownership transfer;
- invitation creation, acceptance, and revocation;
- membership activation, removal, leaving, freezing (Phase 3), and reactivation;
- role assignment and revocation;
- task creation and field edits;
- task assignment, reassignment, pool entry, claiming, and release;
- task status changes with their comments;
- comment creation (Phase 2);
- attachment addition and removal (Phase 2).

### Audit log access

- The company log is available to active company members. The owner and administrators see every company event; other members see events where they are `affected_user`.
- The project log is available to active project members. Project administrators see every project event; other members see task-scoped events and events where they are `affected_user`.

## Comment (Phase 2)

Fields: `id`, `task`, `author`, `body`, `created_at`.

The author must be an active project member when the comment is created. The body holds at most 10,000 characters and may be empty only when the comment has at least one attachment. Comments are immutable in the MVP.

## CommentAttachment and TaskAttachment (Phase 2)

`CommentAttachment` fields: `id`, `comment`, `storage_key`, `original_filename`, `mime_type`, `size`, `uploaded_at`, `removed_at`, `removed_by`.

`TaskAttachment` fields: `id`, `task`, `uploaded_by`, `storage_key`, `original_filename`, `mime_type`, `size`, `uploaded_at`, `removed_at`, `removed_by`.

Files are stored outside PostgreSQL; the database stores metadata and the storage key. A comment can have at most 5 attachments. One upload adds at most 5 files to a task; a task has no total limit. Each file is limited to 10 MB. Allowed formats are JPEG, JPG, PNG, WebP, GIF, PDF, TXT, DOC, DOCX, XLS, XLSX, PPT, and PPTX. Executables, scripts, archives, macro-enabled Office files, and unknown formats are rejected. Who can add and remove attachments is defined in [Roles and task workflow](roles-and-workflow.md#task-fields); removal is audited.

Files are kept as long as their task, so only removal deletes them. Removal keeps the attachment row, sets `removed_at` and `removed_by`, and deletes the file from storage; the comment or task then shows that a file was removed, without its name. A task attachment removed while its task is in `Draft` is a correction: its row is deleted too, so nothing is shown, and the audit event keeps the file details.

## Database constraints

- Unique `username` ignoring letter case; unique `account_code`.
- Unique `(company, user)` company membership; at most one active company membership per user.
- Unique `(project, user)` and `(project, number)` project membership; unique `(membership, role)`.
- Membership status matches its timestamps: active has neither `removed_at` nor `frozen_at`, removed has only `removed_at`, frozen has only `frozen_at`.
- Active company memberships have no `left_at`; inactive ones have it.
- At most one open invitation per `(project, user)` and per `(company, user)`; an invitation is never both accepted and revoked.
- Task participant invariants per status, as defined in [Assignment rules](roles-and-workflow.md#assignment-rules).
- Every audit event has exactly one of `company` or `project`.
- An attachment has both `removed_at` and `removed_by` or neither (Phase 2).

Rules that span several tables, such as owner role invariants and role checks for assigned users, are enforced in application services.

## Indexes

- Project memberships by project and status.
- Tasks by project and status; by assignee and status; by developer and status; by tester and status.
- Invitations by user and expiration date.
- Comments by task and creation date; task attachments by task and upload date.
- Audit events by company, event type, and creation date; by project, event type, and creation date; by task and creation date; by affected user and creation date; by target type, target ID, and creation date.
