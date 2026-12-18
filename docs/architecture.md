# Architecture

This document is the single source of truth for the technical structure: applications, infrastructure, permission enforcement, transactions, services, error handling, request handling, and security layers. Business rules live in [Roles and task workflow](roles-and-workflow.md) and [Data model](data-model.md).

## Approach

The MVP is a Django monolith with server-rendered pages and PostgreSQL. Authentication, permissions, forms, file uploads, and transactions stay in one application. A REST API or single-page frontend can be added later if integrations require it.

## Django applications

| Application | Responsibility | Phase |
|---|---|---|
| `accounts` | Custom user model, account codes, registration, email verification, password reset, sign-in, profile, pending invitations page | 1 |
| `projects` | Projects, ownership, memberships, roles, invitations, member removal and leaving, closing, project permission checks | 1 |
| `tasks` | Tasks, assignment, pools, status transitions, task lists and filters | 1 |
| `audit` | `AuditEvent`, event recording, audit-log querysets | 1 |
| `comments` | Comments, comment and task attachments, upload validation, file access; comment followers (Phase 4) | 2 |
| `notifications` | Outgoing emails, the shared email layout, sending and retries | 4 |

The custom user model must exist before the first migration.

## Layers

- **Views** handle HTTP input and output only.
- **Services** own business rules: permission checks, state checks, the change itself, and its audit event.
- **Models** own data constraints.

Every domain write goes through a service, including administrative ones. Domain models are read-only in Django Admin so admin pages cannot bypass permissions, transactions, or audit events. The user admin shows the email read-only, so an address becomes verified only through the profile.

## Infrastructure

- PostgreSQL stores application data.
- Django sessions handle browser authentication.
- Environment variables hold database, storage, email, and secret settings.
- The application runs from the virtual environment during development, or from its Docker image (Phase 5). Running it on a public server, with HTTPS behind a reverse proxy or a tunnel, is deferred to the public launch ([Innovations](innovations/README.md)).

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
| Mail catcher (Phase 4) | Mailpit, run locally with Docker Compose |

Versions are the latest stable ones at the start of Phase 1. Upgrade them deliberately, one at a time, never as a side effect of another change.

### Docker image (Phase 5)

The whole application can run in Docker next to the development services, so it starts from a clean clone with one command. The image is the base of a later public launch, which adds its own settings ([Innovations](innovations/README.md)).

| Tool | Choice |
|---|---|
| Base image | `python:3.13-slim` |
| Application server | Gunicorn, which runs several Django worker processes instead of `runserver` |
| Static files | WhiteNoise, so Django serves CSS and JavaScript itself when `DEBUG` is off |

- The `app` service in `compose.yaml` belongs to the `app` profile: `docker compose up` still starts only the development services, `docker compose --profile app up --build` starts the application too. It reads the same `.env`; the addresses of the other services and `DEBUG=false` are set in `compose.yaml`.
- On start the container applies migrations, then starts a background loop that runs `send_pending_emails` every 5 minutes ([Email](#email)), then starts Gunicorn as its main process. The loop shares the container to keep one service; a public server with several application containers moves it to a service of its own.
- Inside Docker the application reaches file storage at `http://storage:9000`, a name browsers do not know. Presigned URLs are therefore signed for the address in `S3_PUBLIC_URL`, such as `http://localhost:9000`, while uploads and deletions use `S3_ENDPOINT_URL`. When `S3_PUBLIC_URL` is empty, both use `S3_ENDPOINT_URL`, as in development.
- The image contains no `.env`, virtual environment, or caches (`.dockerignore`), so secrets stay outside it.

### Email

Email is optional for users. It is used for verification, password reset, and [notifications](requirements.md#email-notifications-phase-4). Recipient rules are defined in [Data model](data-model.md#user).

- Development sends mail over SMTP to Mailpit, a local mail catcher in Docker Compose: it accepts every message, delivers none, and shows them in a browser. Tests use Django's in-memory backend.
- Production uses a transactional email provider over SMTP, such as Brevo, Mailgun, Postmark, or Amazon SES, with a verified sender domain (SPF and DKIM records). The SMTP host, port, user, password, TLS switch, timeout, and sender address come from environment variables (public launch, [Innovations](innovations/README.md)). The timeout, 10 seconds by default, keeps a mail server that does not answer from holding up the request that sends an email after its commit; the outbox retries the email later.
- Every email has an HTML and a plain-text version built on one shared layout; the plain text is what mail programs without HTML show.
- Password reset uses Django's built-in views and token generator. The reset form is customized to match only verified emails; when several accounts share the address, each receives its own link that names the username. It is sent directly by Django's view; the user asks again when it does not arrive.
- Email verification uses a signed, time-limited token from `django.core.signing` that contains both the user ID and the email, so a link stops working after the email changes. The link is valid for 3 days.
- Links in emails are built from the `SITE_URL` environment variable, because services that send mail have no HTTP request to take the domain from.

Every other email, notifications and verification, goes through an outbox ([OutgoingEmail](data-model.md#outgoingemail-phase-4)), so a failed send is retried instead of lost:

1. The service creates the outgoing email in the same transaction as the change, so a rolled-back change leaves no email.
2. After the transaction commits (`transaction.on_commit`), the email is sent at once and its row is deleted.
3. A failed send increases `attempts`, logs a warning, and does not fail the request: the change is already saved. The other emails of the same commit are not tried after it and wait for the command, so a mail server that does not answer delays the request by one timeout, not one per email.
4. `manage.py send_pending_emails` sends the remaining emails and, for the same reason, stops at the first failed send. Development runs it by hand; the [Docker image](#docker-image-phase-5) runs it every 5 minutes. An email that failed 5 times or is older than 3 days is deleted with an error log record.
5. The recipient is checked when the email is queued and again when it is sent, because a retry may come days later: a notification goes only to a verified email of an active user whose switch for it is on, a verification email only to an unverified one. An email that must not be sent any more is deleted without sending. Changing the email deletes the user's waiting verification emails.

A sender locks the row and skips rows locked by another sender, so the request and the command never send one email twice. A sender killed after the mail server accepted an email but before its row was deleted sends it again on the next run; in the [Docker image](#docker-image-phase-5) this can happen when the container stops during the outbox loop, because the loop is killed without a graceful stop.

### Browser storage

Interface preferences whose loss or manual editing changes only how a page looks are kept in the browser, not in the database. This needs no models, migrations, or services and works before sign-in.

This table is the complete list of what the application keeps in the browser. A new key is added here before it is used.

| Key | Storage | Value | Written by |
|---|---|---|---|
| `theme` | `localStorage` | `light` or `dark`; the system theme while unset. Django Admin shares the key and writes `auto`, `light`, or `dark`; the site reads any value other than `light` or `dark` as unset, so both follow one choice | `static/js/theme.js` |
| `taskFilter:<project id>` | `localStorage` | The last task list filter of the project, such as `testing_pool`; opened when the list URL has no `filter` | `static/js/task-filter.js` |
| `transitionComment:<task id>:<to status>` | `sessionStorage` | The comment typed in a status transition form, one per transition, kept until the transition is submitted; the sign-in and registration pages delete every such key, because the next user of the tab may be someone else | `static/js/transition-comment.js` |

`localStorage` stays until the user clears it; `sessionStorage` ends with the browser tab.

Django also sets cookies. They carry no preferences and are listed here so that everything kept in the browser is in one place; their security settings are part of [External hardening](#security-layers). One-time messages, such as "Task saved." or "Bob has been removed.", name members and emails, so they wait in the session on the server until the next page shows them, not in a cookie.

| Cookie | Value | Set by |
|---|---|---|
| `sessionid` | The session key of a signed-in user, or of a visitor with a one-time message waiting; `HttpOnly`, so scripts cannot read it | `django.contrib.sessions` |
| `csrftoken` | The CSRF secret that every POST form must match | `CsrfViewMiddleware` |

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

1. **Querysets** return only records of projects where the user has an active membership. Objects outside these querysets respond with 404, or with the same error in a dialog after a form or an action button ([Error handling](#error-handling)), so their existence is not revealed.
2. **Services** validate the required permission and the object state for every write.

Fixed roles map to permission codes in a `ROLE_PERMISSIONS` mapping in application code. A service loads the active membership and its roles once, combines their permission codes, and then runs contextual checks such as status, creator, assignee, developer, or tester. The mapping answers what a role may do in general; contextual checks decide whether it applies to the current object.

Ownership actions check `project.owner` directly instead of using permission codes.

Templates may hide unavailable actions, but the server enforces every write.

## Transactions and locking

Each service runs this sequence inside `transaction.atomic()`:

1. Load and lock the coordination rows with `select_for_update()`.
2. Load the actor's permissions.
3. Run contextual checks, including the closed-project check.
4. Perform the change.
5. Record the audit event.

A failed check rolls back everything.

Every write inside a project starts with `lock_project()` in [projects/access.py](../projects/access.py), or with `lock_task()` in [tasks/services.py](../tasks/services.py), which locks the project and then the task. Writes to one project therefore run one at a time: none can slip past project closing or a member's removal, a user joining a task is never missed by the release of a member who is being removed, and members who join at the same moment get different [member numbers](data-model.md#projectmembership). Writes to different projects do not wait for each other. A new service that writes inside a project calls one of the two functions first and needs no other lock to stay safe from these races.

After the project, a service locks the rows it changes, always in this order, so locks cannot deadlock:

- the task, for task changes, for adding comments and attachments (Phase 2), and for following and unfollowing its comments (Phase 4);
- the task and then the attachment, for removing an attachment, so a second removal of the same file waits and sees it removed (Phase 2);
- the invitation, for its revocation and acceptance;
- the membership, then the member's active tasks, for removal, leaving, and role revocation.

## Services

Services are grouped by application. Exact signatures for each phase are defined in the low-level documentation, for example [Phase 1 services](low-level/phase-1/services.md).

- **accounts**: register a user, set and verify an email address, update a profile, resolve a user by account code.
- **projects**: create, update, close, and reopen a project; transfer ownership; invite, revoke, and accept invitations; assign and revoke roles; remove a member; leave a project.
- **tasks**: create a draft; update task fields; set the assignee or the advance tester; claim from a pool; transition status through `transition_task_status()`; release a member's tasks.
- **audit**: record an event; return the events visible to a user.
- **comments** (Phase 2): add a comment with attachments; add a task attachment; validate an upload; remove an attachment; return a file URL; follow and unfollow a task's comments (Phase 4).
- **notifications** (Phase 4): create an outgoing email; send one; send the pending ones.

All status changes go through `transition_task_status()`, and all assignment changes go through `set_assignee()` or the transition that performs them.

## Error handling

Every kind of error has one way to reach the user. Views pass service errors to `show_error()`, and `PostErrorMiddleware` handles `PermissionDenied` and `Http404` after POST, both in `config/errors.py`.

| Error | Raised by | Opening a page (GET) | Sending a form or pressing an action button (POST) |
|---|---|---|---|
| Rule or state error (`ValidationError`) | Services and forms | — | A page with a form shows it again with the typed values and the error in a dialog, while an error of one form field stays under that field; an action button returns to its page with the error in a dialog |
| Missing permission (`PermissionDenied`) | Services and views | The 403 page | Back to the page of the form or button with the error in a dialog; a form page that posts to itself returns to its task or project page, because opening it again would fail the same way; when the page returned to fails too, for example a task edit page after the user lost the right to edit, the user goes on to its task or project page |
| Missing or foreign object (`Http404`) | Membership-scoped querysets | The 404 page | As for a missing permission; to the project list when the user is no longer a member of the page's project |
| Unexpected error | Anywhere | The 500 page and an error log record | The same |
| Failed CSRF check | `CsrfViewMiddleware` | — | The expired form page and a warning log record |

- An error dialog opens over the page by itself and closes with OK; without JavaScript the message stays on the page as text. Success messages, such as "Task saved.", are a banner at the top of the page and need no click. Django's own sign-in and password views show their errors under the form.
- The 403 and 404 texts do not reveal whether a record exists, so a foreign project and a missing one look the same.
- Logs go to the console (standard error), where Docker collects them: errors of `django.request` (unexpected errors), warnings of `django.security` (CSRF failures, unknown hosts), warnings of the project's applications, and the request lines of the development server (`django.server`). Validation errors, 403, and 404 are expected and are not logged.
- Log records carry no secrets, tokens, passwords, or personal data, such as emails or the original names of uploaded files: a logging filter masks the tokens in logged URLs, such as email verification links, a failed upload is logged with its storage key, and a failed email with its kind and outgoing email ID (Phase 4). Gunicorn keeps its access log off, Gunicorn's default, so the Docker image logs no request URLs at all (Phase 5); a public launch that turns access logs on masks the tokens in them too.

## Request handling

Every URL follows these rules (Phase 3); a test over every URL except Django Admin, which keeps its own staff check, checks the first three.

- Every view declares its HTTP methods, Django's own views included: pages accept GET, pages with a form GET and POST, actions POST only. Other methods get 405.
- Every URL except the public account pages (registration, sign-in, sign-out, email verification, password reset) requires a signed-in user. Sign-out stays public, so a user whose session has expired can still press Log out.
- A URL inside a project loads the project through `member_projects()` and every object through a queryset of that project, so non-members and foreign IDs get 404 ([Permission enforcement](#permission-enforcement)).
- Data changes only on POST with a CSRF token; GET never changes data.
- Input comes through Django forms or is checked against fixed lists, such as the task list filter and sort.
- Redirects go only to URLs built by the application; only Django's sign-in view reads `next`, and it accepts only URLs of this site. The return to a page after an error in a dialog reads the `Referer` header and accepts only a page of this site.
- Templates escape every value; HTML built in Python uses `format_html`, never `mark_safe` or `|safe`.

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

**External hardening** is deferred to the public launch ([Innovations](innovations/README.md)): sign-in and registration rate limiting, account-code lookup throttling, throttling of the confirmation and password reset emails a user can request, security headers, HTTPS and cookie settings, and backups.

Dependency audit and antivirus scanning are deferred; see [Innovations](innovations/README.md).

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
- list pages whose number of database queries does not grow with their rows (Phase 3);
- notification recipients, email preferences, no email about one's own action, no email before the commit, and retries of failed sends (Phase 4).
