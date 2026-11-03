# Architecture

## Recommended approach

The MVP should be a Django monolith with server-rendered pages and PostgreSQL. This keeps authentication, permissions, forms, file uploads, and database transactions in one application.

A separate REST API or JavaScript single-page application is not required initially. They can be added later if external integrations or a separate frontend become necessary.

## Django applications

### `accounts`

Responsible for:

- the custom user model with login and password authentication;
- unique account-code generation;
- public account registration;
- login, logout, and profile editing;
- company and project invitation acceptance.

The custom user model must be created before the first production migration.

### `companies`

Responsible for:

- companies and employee memberships;
- company roles;
- company invitations;
- ownership transfer;
- the employee directory;
- employee removal and company-project membership freezing;
- company-level permission checks.

### `projects`

Responsible for:

- projects;
- project ownership;
- memberships;
- project roles;
- invitations;
- ownership transfer;
- frozen-membership resolution;
- direct employee selection for company projects;
- project-level permission checks.

### `tasks`

Responsible for:

- tasks and assignments;
- task image and document attachments;
- task status transitions;
- priorities and due dates;
- audit-backed status history.

All status changes go through `transition_task_status()`. Responsible-participant changes go through `set_assignee()`. Each service validates the user's project permissions, the current object state, and the requested change before updating the task and writing its audit event in one transaction.

### `comments`

Responsible for:

- task comments;
- comment-attachment metadata;
- upload validation.

## Infrastructure

- PostgreSQL stores application data.
- Django sessions handle browser authentication.
- Local file storage may be used during development.
- Production screenshots and documents should use S3-compatible object storage.
- Environment variables hold database, storage, and secret settings.
- A production deployment should use HTTPS and a reverse proxy.
- Antivirus scanning is outside the MVP; the allowlist, size, MIME type, extension, and detected content-type checks remain mandatory.

## Permission enforcement

Permission checks are required at two levels:

1. Querysets require active project membership and restrict records to that project.
2. Every write operation validates the required role and object relationship.

Fixed MVP roles map to application-defined permission codes in a `ROLE_PERMISSIONS` mapping. A service loads the active membership and its roles once, combines the permission sets for every assigned role, and then performs contextual checks such as task status, creator, assignee, and tester. The permission map answers what a role may generally do; contextual checks decide whether it may do it to the current object.

Initial permission codes should cover project administration, task creation, editing one's own tasks, assignment, pool management, each workflow action, commenting, uploads, attachment removal, and audit-log access. `task_creator` receives task creation, own-task editing, and own-draft finalization permissions. `manager` receives task-management and assignment permissions but not task creation. The exact mapping remains in application code because custom roles are outside the MVP.

Roles are cumulative. Project-administrator permissions allow administrative overrides, but being assigned to development or testing work still requires the corresponding `developer` or `tester` role.

The request flow is: validate HTTP input, load and lock the affected rows, collect role permissions, run contextual checks, perform the change, and write the audit event. A failed check rejects the entire transaction. Closed companies and projects reject every write except reopening by the owner and the close or reopen audit event.

Concurrency-sensitive services run inside `transaction.atomic()` and lock only their coordination rows with `select_for_update()`: the task for claiming, assignment, and status changes; the user and invitation for company-invitation acceptance; and the company or project for ownership transfer, closing, and reopening.

The default `My tasks` filter selects active tasks where the current user is the assignee or selected tester. Production and Closed tasks use a separate completed-tasks filter. These are presentation filters, not security boundaries. Templates may hide unavailable write actions, but the server must enforce every write permission.

## Service boundaries

The following operations should be explicit application services rather than duplicated in views:

- create a company with its initial owner membership and administrator role;
- invite a company employee;
- accept a company invitation while enforcing one active company per user and revoking the user's other pending company invitations;
- remove a company employee and freeze memberships in associated company projects;
- assign or revoke a company-administrator role;
- transfer company ownership;
- close or reopen a company and audit the change;
- create a project with its initial owner membership and administrator role;
- transfer project ownership to another active project administrator;
- close or reopen a project and audit the change;
- reactivate or remove a frozen project membership;
- create a company project and add selected employees with project roles;
- invite a project participant;
- accept an invitation and create membership or reactivate a removed membership without bypassing a frozen one;
- resolve a project invitee by account code;
- assign or revoke a project role;
- create a draft task with automatic defaults and the creator as its initial assignee;
- finalize a draft into `To do` with a developer or development-pool assignment;
- set, replace, or clear the responsible participant through `set_assignee()`;
- claim a task from the development pool;
- claim a task from the testing pool;
- transition a task to any allowed status through `transition_task_status()`;
- reopen a Closed task to Draft with its original creator as assignee;
- close an unnecessary task without deleting it;
- add and validate a comment attachment;
- add and validate a task attachment;
- remove a comment or task attachment as a project administrator.

Views remain responsible for HTTP input and output. Services own business rules, and models own data constraints.

Domain models are read-only in Django Admin. All domain writes, including administrative ones, must use the same application services so they cannot bypass permissions, transactions, audit events, or cross-table invariants.

## Audit and history

Important domain changes are stored as append-only audit events:

- company creation and settings changes;
- company closing and reopening;
- company invitation, membership, role, and ownership changes;
- project creation and settings changes;
- project closing and reopening;
- project ownership transfer;
- invitation creation, acceptance, and revocation;
- membership activation, freezing, reactivation, and removal;
- project role assignment and revocation;
- task creation and editing;
- task assignment and reassignment;
- task pool entry and claiming;
- task status changes with their transition comments;
- comment creation;
- attachment addition and removal.

Each service writes its audit event in the same database transaction as the related change. Audit events must not contain passwords, file contents, session data, or other secrets.

The application exposes separate company and project audit logs. Company owners and administrators see every company event; other active employees see events where they are the affected user. Active project administrators see every project event. Other active project members see all task-scoped events and events whose `affected_user` is the current user. These access rules belong in reusable audit-event querysets.

Task status events are the canonical task history. Optional filters can be added to the project log later without changing event storage or access rules.

Runtime application logs remain separate from the audit log and are not exposed to users.

## Testing priorities

Automated tests should focus on:

- one active company membership per user;
- company- and project-membership timestamp lifecycle;
- rejection of duplicate pending invitations for the same company or project and user;
- company invitation expiration, single acceptance, and rejection when the invitee joins another company first;
- revocation of other pending company invitations after acceptance;
- closed-company and closed-project write rejection with owner reopening;
- company removal with automatic project-membership freezing;
- rejection of company removal while the employee owns an affected project;
- company ownership transfer and owner invariants;
- company-project creation permissions;
- direct employee selection without automatic access for unselected employees;
- invitation ownership, single acceptance, and 3-day expiration;
- account-code uniqueness and invitation lookup;
- project-owner membership and administrator-role invariants;
- project ownership transfer;
- frozen-membership access denial and administrative resolution;
- workflow blocking for tasks assigned to frozen members;
- role assignment only after invitation acceptance;
- project isolation;
- multiple project roles;
- project-wide read access for every active member;
- the default active `My tasks` filter and separate completed-tasks filter without using either as an authorization boundary;
- automatic draft defaults and initial creator assignment;
- task-creator-only creation and editing of the creator's own tasks;
- draft finalization with an atomic `To do` transition and developer or pool assignment;
- manager assignment without task-creation permission;
- reassignment in every unfinished phase with phase-specific developer or tester validation;
- development- and testing-pool visibility;
- separate claim and start operations for both pools;
- role validation when a user claims a pooled task;
- assignee and tester invariants for active task statuses;
- assignment, reassignment, and pool-entry validation;
- pool entry without an assignment comment and with a required comment for any simultaneous status transition;
- permission rules for each role;
- allowed and rejected task transitions;
- Production-to-Closed authorization;
- Closed-to-Draft authorization, reason validation, and assignment reset;
- immutable normal comments;
- comment and attachment access;
- the limit of 5 attachments per comment;
- the 10 MB per-file limit;
- document format and content validation;
- upload validation;
- project-administrator-only attachment removal;
- concurrent claim, invitation acceptance, ownership transfer, and status-transition serialization;
- atomic audit-event creation and audit-log access control.
