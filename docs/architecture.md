# Architecture

This document is the single source of truth for the technical structure: applications, infrastructure, permission enforcement, transactions, services, and security layers. Business rules live in [Roles and task workflow](roles-and-workflow.md) and [Data model](data-model.md).

## Approach

The MVP is a Django monolith with server-rendered pages and PostgreSQL. Authentication, permissions, forms, file uploads, and transactions stay in one application. A REST API or single-page frontend can be added later if integrations require it.

## Django applications

| Application | Responsibility | Phase |
|---|---|---|
| `accounts` | Custom user model, account codes, registration, email verification, password reset, sign-in, profile, pending invitations page | 1 |
| `projects` | Projects, ownership, memberships, roles, invitations, member removal and leaving, closing, project permission checks | 1 |
| `tasks` | Tasks, assignment, pools, status transitions, task lists and filters | 1 |
| `audit` | `AuditEvent`, event recording, audit-log querysets | 1 |
| `comments` | Comments, comment and task attachments, upload validation, file access | 2 |
| `companies` | Companies, employee memberships, company invitations, employee directory, freezing, company permission checks | 3 |

The custom user model must exist before the first migration.

## Layers

- **Views** handle HTTP input and output only.
- **Services** own business rules: permission checks, state checks, the change itself, and its audit event.
- **Models** own data constraints.

Every domain write goes through a service, including administrative ones. Domain models are read-only in Django Admin so admin pages cannot bypass permissions, transactions, or audit events.

## Infrastructure

- PostgreSQL stores application data.
- Django sessions handle browser authentication.
- Environment variables hold database, storage, email, and secret settings.
- Production uses HTTPS behind a reverse proxy.

### Development environment

| Tool | Choice |
|---|---|
| Python | 3.13 |
| Django | 6.1 |
| PostgreSQL | 18, run locally with Docker Compose |
| Database driver | `psycopg` 3 |
| Dependencies | `venv` and a pinned `requirements.txt` |
| Settings | Environment variables, loaded locally from an uncommitted `.env` file |
| Tests | `pytest` with `pytest-django` |
| Lint and format | `ruff` |
| File storage (Phase 2) | RustFS, run locally with Docker Compose; `django-storages` with `boto3` |
| Upload content detection (Phase 2) | `filetype` for images and PDF |

Versions are the latest stable ones at the start of Phase 1. Upgrade them deliberately, one at a time, never as a side effect of another change.

### Email

Email is optional for users. It is used for verification, password reset, and notifications to project administrators when a member leaves. Recipient rules are defined in [Data model](data-model.md#user).

- Development uses Django's console email backend, which prints messages to the terminal.
- Production uses a transactional email provider over SMTP, such as Brevo, Mailgun, Postmark, or Amazon SES, with a verified sender domain (SPF and DKIM records).
- Password reset uses Django's built-in views and token generator. The reset form is customized to match only verified emails; when several accounts share the address, each receives its own link that names the username.
- Email verification uses a signed, time-limited token from `django.core.signing` that contains both the user ID and the email, so a link stops working after the email changes. The link is valid for 3 days.
- Links in emails are built from the `SITE_URL` environment variable, because services that send mail have no HTTP request to take the domain from.
- Emails are sent after the transaction commits (`transaction.on_commit`) so a rolled-back change never sends mail.

### Browser storage

Interface preferences whose loss or manual editing changes only how a page looks are kept in the browser, not in the database. This needs no models, migrations, or services and works before sign-in.

This table is the complete list of what the application keeps in the browser. A new key is added here before it is used.

| Key | Storage | Value | Written by |
|---|---|---|---|
| `theme` | `localStorage` | `light` or `dark`; the system theme while unset. Django Admin shares the key and writes `auto`, `light`, or `dark`; the site reads any value other than `light` or `dark` as unset, so both follow one choice | `static/js/theme.js` |
| `taskFilter:<project id>` | `localStorage` | The last task list filter of the project, such as `testing_pool`; opened when the list URL has no `filter` | `static/js/task-filter.js` |
| `transitionComment:<task id>:<to status>` | `sessionStorage` | The comment typed in a status transition form, one per transition, kept until the transition is submitted | `static/js/transition-comment.js` |

`localStorage` stays until the user clears it; `sessionStorage` ends with the browser tab.

Django also sets cookies. They carry no preferences and are listed here so that everything kept in the browser is in one place; their security settings are part of [External hardening](#security-layers) (Phase 4).

| Cookie | Value | Set by |
|---|---|---|
| `sessionid` | The session key of a signed-in user; `HttpOnly`, so scripts cannot read it | `django.contrib.sessions` |
| `csrftoken` | The CSRF secret that every POST form must match | `CsrfViewMiddleware` |
| `messages` | Signed one-time messages, such as "Task saved.", until the next page shows them | `django.contrib.messages` |

Rules:

- Preferences are not synchronized between browsers or devices. A preference that must follow the user is stored in the profile instead.
- The server never reads or trusts browser storage. Permissions, statuses, assignments, and every other business state stay on the server.
- Tokens, secrets, and personal data are never stored there, because any script on the page can read it. The session stays in Django's `HttpOnly` cookie.

### File storage (Phase 2)

- Files are stored in S3-compatible object storage through `django-storages`, never in PostgreSQL.
- Development uses RustFS, a local S3-compatible server, so storage behavior is identical in every environment. MinIO was the first choice, but it stopped publishing its free Docker images in 2025. The application talks only S3, so the server can be replaced without code changes.
- Files are never served from a public URL. A view checks active project membership and then returns a presigned URL.
- Presigned URLs expire after a configurable time, the `S3_QUERYSTRING_EXPIRE` environment variable, which defaults to 3600 seconds. Anyone holding the link can use it until it expires.
- Uploads are validated by extension, declared MIME type, detected content type, and size before storage.
- The declared MIME type, sent by the browser, must be the extension's type, a known alias of it such as `image/pjpeg`, or unknown: empty or `application/octet-stream`, which browsers send for types the operating system does not know. It proves nothing on its own; the content check decides.
- The content type is detected from the file itself:
  - images and PDF by their first bytes with `filetype`, a pure-Python library that needs no system library on Windows;
  - TXT has no signature, so it is accepted when it decodes as UTF-8 and contains no null bytes;
  - DOC, XLS, and PPT share one container format (OLE) whose first bytes do not tell them apart, so any of them is accepted when it starts with the OLE signature;
  - DOCX, XLSX, and PPTX are ZIP archives, accepted when they contain the format's folder (`word/`, `xl/`, or `ppt/`).
- An Office Open XML file that contains `vbaProject.bin`, in any letter case, carries macros and is rejected. Legacy DOC, XLS, and PPT files are accepted without a macro check; antivirus scanning is deferred ([Innovations](innovations/README.md)).
- Storage keys have the form `projects/<project id>/tasks/<task id>/<random UUID>`. The original filename is kept only in the database, so unusual characters in it cannot affect storage paths.
- Presigned URLs set the response content type to the stored MIME type. Images and PDF files open in the browser; other files are downloaded under their original name.
- A service uploads the files before its transaction and deletes them again when the transaction fails, so a rejected or rolled-back write leaves no files. When storage does not accept a file, the error is logged and the user gets the form back with the typed text and the note "The files could not be saved. Please try again." Files of a removed attachment are deleted after the transaction commits (`transaction.on_commit`). A failed deletion is logged and does not fail the request; files left by it or by a crash stay in storage until a cleanup exists ([Innovations](innovations/README.md)).
- Tests use Django's `InMemoryStorage`, so they run without the storage server.

## Permission enforcement

Permissions are checked at two levels:

1. **Querysets** return only records of projects where the user has an active membership. Objects outside these querysets respond with 404, so their existence is not revealed.
2. **Services** validate the required permission and the object state for every write.

Fixed roles map to permission codes in a `ROLE_PERMISSIONS` mapping in application code. A service loads the active membership and its roles once, combines their permission codes, and then runs contextual checks such as status, creator, assignee, developer, or tester. The mapping answers what a role may do in general; contextual checks decide whether it applies to the current object.

Ownership actions check `project.owner` directly instead of using permission codes.

Templates may hide unavailable actions, but the server enforces every write.

## Transactions and locking

Each service runs this sequence inside `transaction.atomic()`:

1. Load and lock the coordination rows with `select_for_update()`.
2. Load the actor's permissions.
3. Run contextual checks, including the closed-scope check.
4. Perform the change.
5. Record the audit event.

A failed check rolls back everything.

Every write inside a project first locks the project row, then the coordination rows listed below. Writes to one project therefore run one at a time, and no write can slip past project closing or a member's removal, which lock the same row; writes to different projects do not wait for each other. Comments follow this rule from Phase 2; Phase 1 services adopt it in [step 2.6](phases.md#phase-2-steps).

Coordination rows:

- the memberships of the users who may join the task, then the task, for claiming, assignment, and status changes; a user joining a task is not yet among the member's tasks that a release locks, so only the shared membership lock keeps a removal or role revocation from missing that task;
- the invitation, the invitee, and then the project for invitation acceptance; the project lock gives a new member the next free [member number](data-model.md#projectmembership);
- the project or company for ownership transfer, closing, and reopening;
- the task, after the project, for adding comments and attachments, so a concurrent transition to `Closed` cannot slip between the check and the write (Phase 2); the task and then the attachment, after the project, for its removal, which also queues it with a transition to `Closed` and with a second removal of the same file (Phase 2);
- the membership together with its project, then the member's active tasks, for removal, leaving, and role revocation; the fixed order prevents deadlocks with concurrent status changes, and the project lock keeps ownership transfer from choosing a member who is losing `project_admin` at the same moment.

## Services

Services are grouped by application. Exact signatures for each phase are defined in the low-level documentation, for example [Phase 1 services](low-level/phase-1/services.md).

- **accounts**: register a user, set and verify an email address, update a profile, resolve a user by account code.
- **projects**: create, update, close, and reopen a project; transfer ownership; invite, revoke, and accept invitations; assign and revoke roles; remove a member; leave a project.
- **tasks**: create a draft; update task fields; set the assignee or the advance tester; claim from a pool; transition status through `transition_task_status()`; release a member's tasks.
- **audit**: record an event; return the events visible to a user.
- **comments** (Phase 2): add a comment with attachments; add a task attachment; validate an upload; remove an attachment; return a file URL.
- **companies** (Phase 3): create a company; invite, accept, remove, and leave; change administrator roles; transfer ownership; close and reopen; create a company project with selected employees; resolve frozen memberships.

All status changes go through `transition_task_status()`, and all assignment changes go through `set_assignee()` or the transition that performs them.

## Audit recording

Each service records its audit event in the same transaction as the change through one `record_event()` function. Audit-log access rules from [Data model](data-model.md#audit-log-access) are implemented once in reusable querysets.

Runtime application logs are separate and never shown to users.

## Security layers

**Internal security** is built together with every feature from the first commit:

- membership-scoped querysets and service permission checks;
- Django password hashing and password validators;
- CSRF protection and session authentication;
- password reset only through a verified email;
- upload validation and presigned file URLs;
- no secrets in audit events, templates, or the repository.

**External hardening** is completed before release (Phase 4): sign-in and registration rate limiting, account-code lookup throttling, security headers, HTTPS and cookie settings, dependency audit, and backups.

Antivirus scanning is deferred; see [Innovations](innovations/README.md).

## Testing priorities

Automated tests focus on rules whose failure would leak data or corrupt state:

- project isolation and 404 for non-members;
- permission codes for each role and the administrator's lack of task permissions;
- every allowed and rejected status transition;
- participant invariants for every status, including keeping `developer` and `tester` through rework;
- pool claiming with role validation, and claim and start as separate operations;
- the open-invitation uniqueness rule, expiration, single acceptance, and acceptance by the invited user only;
- owner invariants and ownership transfer;
- member removal, leaving, and role revocation with the task release rules;
- closed-project write rejection and owner reopening;
- audit events created atomically with each change, and audit-log access;
- concurrent claiming, invitation acceptance, and status transitions, and a user joining a task during their removal or role revocation;
- email verification, re-verification after an email change, and password reset limited to verified emails;
- upload limits and validation (Phase 2);
- company membership, freezing, and closing rules (Phase 3).
