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
- company-level permission checks.

### `projects`

Responsible for:

- projects;
- project ownership;
- memberships;
- project roles;
- invitations;
- direct employee selection for company projects;
- project-level permission checks.

### `tasks`

Responsible for:

- tasks and assignments;
- task image and document attachments;
- task status transitions;
- priorities and due dates;
- audit-backed status history.

Status changes should go through one service function that validates the user's project roles and the requested transition.

### `comments`

Responsible for:

- task comments;
- screenshot metadata;
- upload validation;
- comment moderation.

## Infrastructure

- PostgreSQL stores application data.
- Django sessions handle browser authentication.
- Local file storage may be used during development.
- Production screenshots and documents should use S3-compatible object storage.
- Environment variables hold database, storage, and secret settings.
- A production deployment should use HTTPS and a reverse proxy.

## Permission enforcement

Permission checks are required at two levels:

1. Querysets require active project membership and restrict records to that project.
2. Every write operation validates the required role and object relationship.

The default `My tasks` filter selects active tasks where the current user is the assignee or selected tester. Production and Closed tasks use a separate completed-tasks filter. These are presentation filters, not security boundaries. Templates may hide unavailable write actions, but the server must enforce every write permission.

## Service boundaries

The following operations should be explicit application services rather than duplicated in views:

- create a company with its initial owner membership and administrator role;
- invite a company employee;
- accept a company invitation while enforcing one active company per user;
- remove a company employee without changing project memberships;
- assign or revoke a company-administrator role;
- transfer company ownership;
- create a project with its initial owner membership and administrator role;
- create a company project and add selected employees with project roles;
- invite a project participant;
- accept an invitation and create or reactivate membership without roles;
- resolve a project invitee by account code;
- assign or revoke a project role;
- create a task with automatic defaults and the creator as its initial assignee;
- assign a developer or send a task to the development pool;
- claim a task from the development pool;
- transition a task to Ready for testing with a selected tester or cleared testing-pool assignment;
- claim a task from the testing pool;
- reassign the current responsible participant;
- transition a task to another status;
- close an unnecessary task without deleting it;
- add and validate a screenshot;
- add and validate a task file;
- remove a comment or task attachment as a project administrator.

Views remain responsible for HTTP input and output. Services own business rules, and models own data constraints.

## Audit and history

Important domain changes are stored as append-only audit events:

- company creation and settings changes;
- company invitation, membership, role, and ownership changes;
- project creation and settings changes;
- invitation creation, acceptance, and revocation;
- membership activation and removal;
- project role assignment and revocation;
- task creation and editing;
- task assignment and reassignment;
- task pool entry and claiming;
- task status changes with their transition comments;
- comment creation, editing, and moderation;
- attachment addition and removal.

Each service writes its audit event in the same database transaction as the related change. Audit events must not contain passwords, file contents, session data, or other secrets.

The application exposes separate company and project audit logs. Company owners and administrators see every company event; other active employees see events where they are the affected user. Active project administrators see every project event. Other active project members see all task-scoped events and events whose `affected_user` is the current user. These access rules belong in reusable audit-event querysets.

Task status events are the canonical task history. Optional filters can be added to the project log later without changing event storage or access rules.

Runtime application logs remain separate from the audit log and are not exposed to users.

## Testing priorities

Automated tests should focus on:

- one active company membership per user;
- company invitation expiration, single acceptance, and rejection when the invitee joins another company first;
- company removal without automatic project-access revocation;
- company ownership transfer and owner invariants;
- company-project creation permissions;
- direct employee selection without automatic access for unselected employees;
- invitation ownership, single acceptance, and 3-day expiration;
- account-code uniqueness and invitation lookup;
- project-owner membership and administrator-role invariants;
- role assignment only after invitation acceptance;
- project isolation;
- multiple project roles;
- project-wide read access for every active member;
- the default active `My tasks` filter and separate completed-tasks filter without using either as an authorization boundary;
- automatic task defaults and initial creator assignment;
- development- and testing-pool visibility;
- role validation when a user claims a pooled task;
- assignee and tester invariants for active task statuses;
- assignment, reassignment, and pool-entry validation;
- pool entry without an assignment comment and with a required comment for any simultaneous status transition;
- permission rules for each role;
- allowed and rejected task transitions;
- Production-to-Closed authorization;
- comment and screenshot access;
- the limit of 5 screenshots per comment;
- the 10 MB per-file limit;
- document format and content validation;
- upload validation;
- project-administrator-only attachment removal;
- atomic audit-event creation and audit-log access control.
