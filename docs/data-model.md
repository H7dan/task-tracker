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

## Company

A company is optional. A user may have no company or one active company membership.

Fields:

- `id`;
- `name`;
- `description`;
- `created_by`;
- `owner`;
- `is_closed`;
- `closed_at`, optional;
- `created_at`;
- `updated_at`.

The creator becomes the initial owner, an active member, and a company administrator in the same transaction. The owner must remain an active company administrator until ownership is transferred.

Ownership can be transferred only by the current owner and only to another active company member. The previous owner remains a company member and administrator unless their role is changed separately.

The owner can close and reopen the company. Closing sets `is_closed` to true and records `closed_at`; reopening clears both values. A closed company and all projects associated with it remain readable but reject every other data change, including invitations, membership changes, task changes, comments, and uploads. Existing membership states are not changed. Closing and reopening are audited.

## CompanyMembership

Represents a user's current or previous participation in a company.

Fields:

- `id`;
- `company`;
- `user`;
- `role`;
- `is_active`;
- `joined_at`;
- `left_at`, optional.

Initial role codes:

- `company_admin`;
- `employee`.

The pair of `company` and `user` must be unique so a previous membership can be reactivated. A conditional unique constraint on `user` where `is_active` is true ensures that a user belongs to at most one company at a time.

`joined_at` records the first time the user joined the company. Deactivation sets `is_active` to false and `left_at` to the current time. Reactivation keeps the original `joined_at`, sets `is_active` to true, and clears `left_at`; the reactivation time remains available through `AuditEvent`.

Company owners and administrators can create company projects and select active company members for those projects. Company membership alone does not grant access to any project.

## CompanyInvitation

Fields:

- `id`;
- `company`;
- `user`;
- `invited_by`;
- `expires_at`;
- `accepted_at`;
- `revoked_at`;
- `created_at`.

The invitee is resolved by account code. Invitations expire 3 days after creation, can be accepted only by the selected user, and are single-use. Acceptance creates or reactivates a company membership with the `employee` role. It must run in a transaction and fail if the user already has an active company membership. A user may hold pending invitations from different companies; accepting one revokes the others in the same transaction.

Only one pending, unexpired invitation may exist for the same company and user. The user may still have invitations to projects and to other companies.

## Project

Fields:

- `id`;
- `company`, optional;
- `name`;
- `description`;
- `is_closed`;
- `closed_at`, optional;
- `created_by`;
- `owner`;
- `created_at`;
- `updated_at`.

`created_by` records the original creator and never changes. `owner` identifies the current owner. On project creation both fields reference the creator, who also receives an active membership and the `project_admin` role in the same transaction.

The owner must remain an active project member with the `project_admin` role. Only the current owner can transfer ownership, and the recipient must be another active project administrator. The owner cannot be frozen, removed, or lose that role before ownership is transferred.

The owner can close and reopen the project. Closing sets `is_closed` to true and records `closed_at`; reopening clears both values. A closed project remains readable to its active members but rejects every other data change. A project associated with a closed company is also read-only even when the project itself is not closed. Closing and reopening are audited.

An empty `company` field identifies a personal project. A company project can be created only by the company owner or an active company administrator. During creation, they can select active company members and assign their project roles without separate project invitations. Each selected user still receives an explicit `ProjectMembership`; unselected company members cannot access the project.

Users outside the company can join a company project through the normal project invitation flow. The company association does not replace project membership or project-level permission checks.

## ProjectMembership

Represents a user's current participation in a project. This is the project participant table; profile and authentication data remain on `User`.

Fields:

- `id`;
- `project`;
- `user`;
- `status`;
- `activated_at`;
- `frozen_at`, optional;
- `removed_at`, optional.

Initial status values:

- `active`;
- `frozen`;
- `removed`.

The pair of `project` and `user` must be unique. Accepting an invitation creates a membership or reactivates one with `removed` status. A frozen membership can be reactivated only by a project administrator. Removing a participant sets `removed` status and removes role assignments. Previous activation, freezing, removal, and role changes remain available through `AuditEvent`.

On creation or reactivation, `status` is `active`, `activated_at` is set to the current time, and `frozen_at` and `removed_at` are cleared. Freezing sets `status` to `frozen`, records `frozen_at`, and clears `removed_at`. Removal sets `status` to `removed`, records `removed_at`, and clears `frozen_at`. `activated_at` retains the most recent activation time while inactive; full lifecycle history remains in `AuditEvent`.

Removing a user from a company sets their memberships in projects associated with that company to `frozen`. Roles and task assignments are retained, but a frozen membership grants no project access or actions. The freeze does not affect personal projects or projects associated with another company.

A project administrator can return a frozen membership to `active`, keeping the user as an external participant, or set it to `removed` after resolving active assignments. Tasks assigned to a frozen member remain blocked from workflow changes until the member is reactivated or the task is reassigned.

If the user owns any affected company project, the company-removal transaction is rejected until each project is transferred to another active project administrator.

## MembershipRole

Connects a project membership to one fixed role. The role grants permissions only while the membership status is `active`.

Fields:

- `id`;
- `membership`;
- `role`.

Initial role codes:

- `project_admin`;
- `manager`;
- `task_creator`;
- `developer`;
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

The administrator enters an account code to resolve the user. The invitation stores the resulting user relation rather than relying on the code as a foreign key. Acceptance creates a membership or reactivates a removed membership without roles; it cannot bypass a frozen membership. A project administrator assigns roles afterward.

Only one pending, unexpired invitation may exist for the same project and user. Invitations for the same user to different projects are independent.

## Task

Fields:

- `id`;
- `project`;
- `title`, optional;
- `description`, optional;
- `status`;
- `priority`;
- `created_by`;
- `assignee`, optional;
- `tester`, optional;
- `due_date`, optional;
- `created_at`;
- `updated_at`.

Creating a task requires the `task_creator` or `project_admin` role and no manually completed task fields. The service sets its project, creator, initial `Draft` status, default `medium` priority, and `assignee` to the creator. Empty titles are displayed as `Untitled task #<id>`.

The creator can edit the details of a task they created, including after it leaves `Draft`. To finalize a draft, the creator changes its status to `To do` and, in the same operation, assigns an active developer or clears `assignee` to send it to the development pool. Outside this draft-finalization operation, only a manager or project administrator can change the responsible participant or send a task to a pool.

`assignee` identifies the participant currently responsible for the task, regardless of their project role. It initially identifies the creator while the task is in `Draft`. An active developer can claim a development-pool task, which sets `assignee` to that developer without starting work automatically.

The optional `tester` reserves the task for a specific active member with the tester role. When a task enters `Ready for testing`, `assignee` becomes its selected tester. If no tester is selected, or a manager or project administrator explicitly chooses the testing pool, both `tester` and `assignee` are cleared. An active tester can claim a testing-pool task, which sets both fields to that user.

The development pool contains unassigned tasks in `To do` or `Rework`. The testing pool contains unassigned tasks in `Ready for testing`. Moving a task to `Rework` clears its assignee unless a manager or project administrator selects a developer in the same operation. Moving a task to `Production` or `Closed` clears its assignee without placing it in a pool.

An `In progress` task requires an active developer as `assignee`. A `Testing in progress` task requires the same active tester in both `tester` and `assignee`. These invariants apply even when a manager or project administrator performs the status transition.

Managers and project administrators can change the responsible participant at any time in an unfinished workflow phase. `To do`, `In progress`, and `Rework` require an active developer; `Ready for testing` and `Testing in progress` require an active tester. `Draft` remains assigned to its creator, while `Production` and `Closed` remain unassigned.

The creator of a task, a manager, or a project administrator can reopen it from `Closed` to `Draft`. Reopening requires a non-empty reason and an active project membership for the original creator, clears `tester`, restores the original creator as `assignee`, and creates a status-change audit event. The creator or a project administrator must then finalize the draft through the normal `Draft` to `To do` operation.

Assignment and pool changes must go through a service that validates active project membership, the task phase, and the required role. Every change is recorded in the audit log.

Sending a task to a pool does not require a comment of its own. A status transition performed in the same operation still requires its normal transition comment.

If the assignee or tester membership becomes frozen, the existing references remain for administrative review, but the task cannot change status until a project administrator reassigns it or reactivates the membership.

Suggested priority values:

- low;
- medium;
- high;
- critical.

## AuditEvent

Stores append-only audit events for important changes inside a company or project.

Fields:

- `id`;
- `event_type`;
- `company`, optional;
- `project`, optional;
- `task`, optional;
- `actor`, optional for system actions;
- `affected_user`, optional;
- `target_type`;
- `target_id`;
- `changes`, containing only the non-sensitive values needed to explain the event;
- `created_at`.

Initial event types cover:

- company creation and settings changes;
- company closing and reopening;
- company invitation creation, acceptance, and revocation;
- company membership and administrator-role changes;
- company ownership transfer;
- project creation and settings changes;
- project closing and reopening;
- project ownership transfer;
- invitation creation, acceptance, and revocation;
- membership activation, freezing, reactivation, and removal;
- project role assignment and revocation;
- task creation and editing;
- task assignment and reassignment;
- task status changes;
- comment creation;
- attachment addition and removal.

Every event belongs to exactly one scope: either `company` or `project`. Company events use `company`; project, task, comment, and attachment events use `project`. The `task` field supports task-based audit filtering but does not restrict visibility between active project members. `target_type` and `target_id` identify the object changed by the event.

For a task status change, `changes` contains `from_status`, `to_status`, and the immutable transition comment. These events form the task's status history, so a separate `TaskStatusHistory` table is not required.

Each event type defines its allowed scope, target, and `changes` fields in application code. Task, comment, and attachment events require both `project` and `task`.

Audit events are created in the same transaction as the related change. They are never edited or deleted through the application. Passwords, password hashes, session data, file contents, and other secrets must not be stored in `changes`.

The company audit log is available only to active company members. The company owner and administrators can query every company event; other members can query events where they are `affected_user`.

The project audit log is available only to active project members. Project administrators can query every project event. Other members can query every task-scoped event and events where they are `affected_user`.

## Comment

Fields:

- `id`;
- `task`;
- `author`;
- `body`;
- `created_at`;

The author must have active membership in the task's project when the comment is created.

Comments cannot be edited, deleted, or moderated in the MVP.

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

Comment attachments support the same image and document formats as task attachments. Each attachment is limited to 10 MB.

Only a project administrator can remove a comment attachment. The removal must create an audit event.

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

Antivirus scanning is not included in the MVP. The format allowlist, file-size limit, MIME type, extension, and detected content-type checks still apply.

Only a project administrator can remove a task attachment. The removal must create an audit event.

## Recommended database constraints and indexes

- Unique user login.
- Unique account code.
- Unique company membership per user and company.
- At most one active company membership per user.
- Unique project membership per user and project.
- Unique role assignment per membership and role.
- Check project membership status values and their status timestamps.
- Check that active project memberships have neither `frozen_at` nor `removed_at`, frozen memberships have only `frozen_at`, and removed memberships have only `removed_at`.
- Check that active company memberships have no `left_at` and inactive memberships have one.
- Check that `closed_at` is set exactly when a company or project is closed.
- Index project memberships by project and status.
- Index tasks by project and status.
- Index tasks by assignee and status.
- Index tasks by tester and status.
- Index comments by task and creation date.
- Index task attachments by task and upload date.
- Index company invitations by user, expiration date, and acceptance state.
- Index company audit events by company, event type, and creation date.
- Index audit events by affected user and creation date.
- Index audit events by project, event type, and creation date.
- Index audit events by task and creation date.
- Index audit events by target type, target ID, and creation date.
- Check that every audit event has exactly one of `company` or `project`.
- Validate that the project owner has an active membership with the project-administrator role.
- Reject freezing or removing a project owner until ownership is transferred.
- Validate that the company owner has an active membership with the company-administrator role.
- Validate that a company project creator is the company owner or an active company administrator.
- Validate that task assignments belong to the same project in application services.
- Validate the developer or tester role when a user claims a task from the corresponding pool.
- Validate the assignee and tester invariants for active task statuses.

## Task visibility query rules

- Every task query requires an active membership in the task's project.
- Every active project member can query every task in that project.
- The default `My tasks` list filter is `(assignee=user OR tester=user) AND status IN active_statuses`.
- Active statuses are `Draft`, `To do`, `In progress`, `Ready for testing`, `Testing in progress`, and `Rework`.
- Separate list filters expose all tasks, the development pool, the testing pool, and completed tasks.
- The completed-tasks filter contains `Production` and `Closed`.
- List filters are presentation choices and must not be reused as permission checks.
- Comment, attachment, and task-history queries inherit access through active project membership.
