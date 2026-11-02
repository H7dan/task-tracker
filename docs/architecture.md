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
- project invitation acceptance.

The custom user model must be created before the first production migration.

### `projects`

Responsible for:

- projects;
- memberships;
- project roles;
- invitations;
- project-level permission checks.

### `tasks`

Responsible for:

- tasks and assignments;
- task image and document attachments;
- task status transitions;
- priorities and due dates;
- status history.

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

1. Querysets apply both active project membership and task assignment visibility.
2. Every write operation validates the required role and object relationship.

Templates may hide unavailable actions, but this is not a security boundary. The server must enforce every permission.

## Service boundaries

The following operations should be explicit application services rather than duplicated in views:

- invite a project participant;
- accept an invitation;
- resolve a project invitee by account code;
- assign or revoke a project role;
- assign an executor and tester;
- publish a task after validating both assignments;
- reassign an executor or tester;
- transition a task to another status;
- close an unnecessary task without deleting it;
- add and validate a screenshot;
- add and validate a task file.

Views remain responsible for HTTP input and output. Services own business rules, and models own data constraints.

## Audit and history

Task status changes remain in `TaskStatusHistory`, which is the canonical history shown on a task.

Other important domain changes are stored as append-only audit events:

- invitation creation, acceptance, and revocation;
- membership activation and removal;
- project role assignment and revocation;
- task assignment and reassignment;
- comment moderation.

Each service writes its audit event in the same database transaction as the related change. Audit events must not contain passwords, file contents, session data, or other secrets.

The account audit view shows events where the current user is the affected account. The project audit view is restricted to active project administrators. Both views sort by creation time and may filter by event type.

Event recording is implemented with the corresponding service. User-facing audit views may be added after the core workflows are working, because events recorded earlier remain available.

Runtime application logs remain separate from the audit log and are not exposed to users.

## Testing priorities

Automated tests should focus on:

- invitation ownership, single acceptance, and 3-day expiration;
- account-code uniqueness and invitation lookup;
- project isolation;
- multiple project roles;
- visibility rules for administrators, creators, clients, executors, and testers;
- rejection of unassigned task publication;
- assignment and reassignment validation;
- permission rules for each role;
- allowed and rejected task transitions;
- comment and screenshot access;
- the limit of 5 screenshots per comment;
- the 10 MB per-file limit;
- document format and content validation;
- upload validation;
- atomic audit-event creation and audit-log access control.
