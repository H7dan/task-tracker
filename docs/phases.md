# Implementation Phases

The MVP is delivered in five phases. Each phase produces a working application and builds on the previous one without redesigning it.

## Steps

Every phase is split into steps. Each step is small enough for one focused work session and ends with passing tests and lint checks, a [learning note](learning/en/README.md), [trimmed low-level documents](documentation-guide.md#lifecycle-of-low-level-documents) for the implemented parts, and a commit.

Pages of a coding step are styled with the shared stylesheet in the same step; there is no separate design step.

Changes that come up during a step, such as after reviewing its pages, are handled by size:

- small presentation fixes that change no rule are made in the same step;
- a new rule or page goes into the row of a later step of the phase;
- a larger idea goes to [Innovations](innovations/README.md).

Two kinds of steps differ:

- **Documentation steps** (`N.0`) end with low-level documentation that meets the [definition of done](documentation-guide.md#definition-of-done), a refined step table for the phase, and a commit. They need no learning note.
- **Acceptance steps** close every phase. They check the phase's **Done when** criteria in the running application, review the phase's code, and decide or move to [Innovations](innovations/README.md) every open question of the phase that could wait. They end with a learning note and a commit like other steps.

Steps are started with the `/step` command in Claude Code (`.claude/commands/step.md`).

## Phase 1: Core

Accounts, projects, and the complete task workflow.

- Registration with login and password, sign-in, profile, optional email with verification, and password reset.
- Account codes, project invitations, and the pending invitations page.
- Projects, ownership transfer, closing and reopening.
- Memberships, roles, member removal, leaving, and role revocation with task release.
- Tasks, assignment, pools, and every status transition.
- Task list filters.
- Audit events and the project audit log.

**Done when:** a team can run a task from draft to closure with every role, the permission and workflow tests pass, and migrations initialize an empty database.

Low-level documentation: [Phase 1](low-level/phase-1/).

### Phase 1 steps

| Step | Scope |
|---|---|
| 1.1 | Project skeleton: settings, Docker Compose, test and lint setup, custom user model with account codes |
| 1.2 | Accounts: registration, sign-in, profile, email verification, password reset |
| 1.3 | Projects, memberships, roles, permission helpers, and audit event recording |
| 1.4 | Account-code lookup, project invitations, and the pending invitations page |
| 1.5 | Tasks: model, draft creation, field editing, and draft pool claiming. The task page shows fields, participants, and the edit and claim actions. The basic task list shows every project task with pagination, without filter tabs |
| 1.6 | Task lifecycle: status transitions with comments, finalization, assignment operations, development and testing pool claiming, manager reassignment, and the advance tester. The task page gets the transition, assign, and tester actions and the status history |
| 1.7 | Member removal, leaving, and role revocation with task release, which is the first way a draft enters the draft pool; the release marker on the task page; project closing, reopening, and ownership transfer |
| 1.8 | Task list filter tabs with the release marker in pool tabs, sorting by column, [browser storage](architecture.md#browser-storage) for the last task list filter, the audit log page, and the remaining workflow tests |
| 1.9 | Member names: every member gets a number in order of joining, kept on rejoining and never reused; a member without a name is shown as `Member N`, a named one by name; a click on a name opens a profile card with the name, project roles, joining date, and open task count. The account code is shown only in the user's own profile; pending invitations show the project name and the inviter's name when they have one. Readable audit log rows: a short event label, the actor, and a sentence such as "moved Task #3 to Testing" instead of event codes |
| 1.10 | Visual design: consistent layout and styles for every Phase 1 page on the shared stylesheet and theme palette, primary and secondary actions, a 5-second pause before confirming hard-to-undo actions, task status and priority markers, narrow screens, and error pages; [browser storage](architecture.md#browser-storage) for unsent transition comments; the theme key clash with Django Admin, which writes `auto` to the same `localStorage` key `theme` |
| 1.11 | Phase 1 acceptance |

## Phase 2: Comments and files

- Task comments.
- Comment and task attachments with upload validation.
- S3-compatible storage (RustFS in development) with presigned URLs.
- Attachment removal by project administrators.

**Done when:** members can discuss tasks and share files, non-members cannot get file URLs, and upload limits are tested.

Low-level documentation: [Phase 2](low-level/phase-2/).

### Phase 2 steps

| Step | Scope |
|---|---|
| 2.0 | Low-level documentation for Phase 2; decide the files and storage open questions |
| 2.1 | RustFS in Docker Compose with a one-off container that creates the bucket, `django-storages` and `boto3` settings from environment variables, the empty `comments` application, and `InMemoryStorage` for tests |
| 2.2 | Comments without files: the `Comment` model, `add_comment`, `can_comment`, the `comment.created` event and its audit log row, and the Comments section with its form on the task page |
| 2.3 | Upload validation with `filetype` and the macro check, comment attachments with the `Attachment` base model (the empty-comment check in `static/js/comment-form.js` then allows an empty body with files), the file URL with presigned redirects, and upload limit tests |
| 2.4 | Task attachments and the Attachments section, attachment removal by project administrators with the confirmation question and the Remove button on task and comment files, the `attachment.added` and `attachment.removed` events and their audit log rows |
| 2.5 | Compact task page: fields on the left and the description on the right, the status history in a collapsible panel closed by default, and a compact comment form with a paperclip button for files and the Add comment button inside the text area, so comments get more room. Chosen files are shown with a × to take them back before sending, and the comment text area grows with its text. Task files move to the edit page of a draft and are shown under the description; the draft's editors add and remove them, and a file removed from a draft leaves no row. The Attachments section and its upload URL are removed. File links open in a new tab |
| 2.6 | Phase 2 acceptance; Phase 1 services adopt the project lock rule from [Transactions and locking](architecture.md#transactions-and-locking), including whether `_lock_memberships` in `tasks/services.py` is still needed, with concurrency tests for writes during project closing and member removal |

## Phase 3: Code audit and consolidation

The code of Phases 1 and 2 is reviewed before new features are added, so later code builds on shared mechanisms instead of copying them. Behavior visible to users does not change, except for the changes the user decided in step 3.0: errors of forms and action buttons in a dialog over the page, service error texts that follow [Requirements](requirements.md#users-and-accounts), and the project list after sign-in.

- Error contract: every kind of error, how it is shown to the user, where it is caught, and what is logged.
- One place for every repeated piece: error handling in views, interface components (templates, styles, and scripts), and service and permission logic.
- Request contract: every URL with its HTTP method, access check, and input validation, so no request changes data without passing the checks.
- Review of the data kept in the browser and on the server: nothing that is not needed, no secrets or personal data where they do not belong.

**Done when:** the error and request contracts are documented, repeated logic found by the audit lives in one place, a test checks every URL for sign-in, project membership, and allowed HTTP methods, and the existing tests pass unchanged, except the ones that check the error display changed in step 3.1 and the page link test of the task list, which reads the HTML-escaped links of step 3.2.

### Phase 3 steps

Low-level documentation: [Phase 3 code inventory](low-level/phase-3/audit.md); the audit findings F1 to F21 named below are fixed.

| Step | Scope |
|---|---|
| 3.0 | Audit inventory: views, errors, template partials, styles, scripts, and data kept in the browser and on the server; the list of findings and a refined step table |
| 3.1 | [Error contract](architecture.md#error-handling) (F1-F4): console logging of unexpected errors and security warnings; one helper for service errors in views that shows every message; error messages in a dialog over the page while success messages stay a banner; `PermissionDenied` and `Http404` after a POST return to the page, or to the project list, with the error dialog; the view tests that expected 403 or 404 after a POST follow the new display |
| 3.2 | Interface consistency (F5-F10): one dialog script in the base template and one loading convention for scripts; the shared form page moves to `templates/` with a back link and the project name on project pages; a pagination partial; one date and time format; inline scripts move to `static/js/`; the task edit page's Save button and back link, and one release marker partial |
| 3.3 | Repeated logic (F11-F16): one place to load a member's project and task in views, one status-to-pool mapping, one way to load permissions, the status history in a selector, service error texts with member labels and role names, and the project list after sign-in |
| 3.4 | [Request contract](architecture.md#request-handling) (F17-F19): every view declares its methods, a test over every URL checks sign-in, membership, and allowed methods, and the user admin can no longer change an email without its verification |
| 3.5 | Data review (F20-F21): browser storage and cookies, flash message texts, database fields, audit event data, and log records |
| 3.6 | Phase 3 acceptance, including a query count check for list pages (N+1 queries) and a test coverage report |

## Phase 4: Email notifications

- A local mail catcher in development, so emails are sent over SMTP and read in a browser.
- One shared email layout with HTML and plain-text versions; existing emails move to it.
- An outbox that keeps every email until it is sent and retries failed ones.
- Email preferences in the profile.
- Emails about invitations, task assignment, tasks returned to rework or sent to testing, and new comments; members follow a task's comments to receive them ([Requirements](requirements.md#email-notifications-phase-4)).

**Done when:** every notification email is created in the transaction of its change and sent after it commits, only to verified addresses of users who have not turned it off and did not act themselves, a failed send is retried, and these rules are tested.

Low-level documentation: [Phase 4](low-level/phase-4/).

### Phase 4 steps

| Step | Scope |
|---|---|
| 4.0 | Low-level documentation for Phase 4; decide the email open questions |
| 4.1 | Mailpit in Docker Compose, SMTP settings and the sender address from environment variables, the `notifications` application with `OutgoingEmail`, `queue_email`, `deliver`, and `manage.py send_pending_emails`, the shared HTML and plain-text layout; the verification, password reset, and member left emails move to it |
| 4.2 | Email preferences: the six switches on `User` and the Email notifications section of the profile, `PREFERENCE_FIELDS` and the switch check in `queue_email`; invitation, task assigned, rework, and testing emails with their `OutgoingEmail` kinds |
| 4.3 | Following a task's comments: `TaskSubscription`, the follow and unfollow buttons on the task page, the author follows on commenting, follows end with the membership; comment emails (the `comment` kind exists since 4.2) |
| 4.4 | Phase 4 acceptance |

## Phase 5: Deployment readiness

The application is packaged and documented so that it can be started on a public server. Buying hosting and a domain is not part of the phase ([Innovations](innovations/README.md)).

- Docker image of the application and a production Docker Compose file.
- External security hardening listed in [Architecture](architecture.md#security-layers).
- Backups with a tested restore.
- A deployment guide.

**Done when:** the production Docker Compose file starts the application from a clean clone by following the deployment guide, `manage.py check --deploy` reports no warnings, rate limits are tested, and a backup has been restored.

### Phase 5 steps (preliminary)

Refined in step 5.0, which chooses the deployment tools.

| Step | Scope |
|---|---|
| 5.0 | Choose the application server, reverse proxy, static file serving, rate limiting, and scheduled job tools; record the choices in [Architecture](architecture.md) |
| 5.1 | Docker image and production Docker Compose: application server, reverse proxy with HTTPS and a request body size limit for uploads (5 files of 10 MB), static files, migrations on start, health check, and logs, with access logs that do not keep URL tokens ([Error handling](architecture.md#error-handling)) |
| 5.2 | Production settings from environment variables and hardening: sign-in and registration rate limiting, account-code lookup throttling, throttling of the confirmation email resend and password reset requests (today a user can send any number of confirmation emails to an address they entered), security headers, and cookie settings |
| 5.3 | Scheduled backups of the database and files with a restore check; a scheduled `clearsessions`, which deletes expired sessions from the database, and `send_pending_emails` every 5 minutes ([Email](architecture.md#email)); the deployment guide, including production SMTP settings |
| 5.4 | Phase 5 acceptance: start the production setup from a clean clone and run the hardening checklist |
