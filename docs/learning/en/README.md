# Learning Notes

These notes explain what has been built and how the technologies behind it work. They are for studying the code, not for looking up rules: business rules live in the documents listed in the [Documentation guide](../../documentation-guide.md).

Russian translation: [learning/ru](../ru/README.md).

## How to read

1. Read the step notes in order. Each one says what was built and links to the technologies it uses.
2. Open a technology note the first time a step links to it.
3. Notes up to step 1.11 also have "Check it yourself" commands and self-check questions; notes from Phase 2 on are short and have neither.

## Steps

| Step | Note |
|---|---|
| 1.1 | [Project skeleton](steps/1.1-project-skeleton.md) |
| 1.2 | [Accounts](steps/1.2-accounts.md) |
| 1.3 | [Projects, memberships, and roles](steps/1.3-projects-and-roles.md) |
| 1.4 | [Invitations](steps/1.4-invitations.md) |
| 1.5 | [Tasks](steps/1.5-tasks.md) |
| 1.6 | [Task lifecycle](steps/1.6-task-lifecycle.md) |
| 1.7 | [Member removal and ownership](steps/1.7-member-removal-and-ownership.md) |
| 1.8 | [Task list and audit log](steps/1.8-task-list-and-audit-log.md) |
| 1.9 | [Member names](steps/1.9-member-names.md) |
| 1.10 | [Visual design](steps/1.10-visual-design.md) |
| 1.11 | [Phase 1 acceptance](steps/1.11-phase-1-acceptance.md) |
| 2.1 | [File storage](steps/2.1-file-storage.md) |
| 2.2 | [Comments](steps/2.2-comments.md) |
| 2.3 | [Comment attachments](steps/2.3-comment-attachments.md) |
| 2.4 | [Task attachments and removal](steps/2.4-task-attachments.md) |
| 2.5 | [Compact task page](steps/2.5-compact-task-page.md) |
| 2.6 | [Phase 2 acceptance](steps/2.6-phase-2-acceptance.md) |
| 3.1 | [Error contract](steps/3.1-error-contract.md) |
| 3.2 | [Interface consistency](steps/3.2-interface-consistency.md) |
| 3.3 | [Repeated logic](steps/3.3-repeated-logic.md) |
| 3.4 | [Request contract](steps/3.4-request-contract.md) |
| 3.5 | [Data review](steps/3.5-data-review.md) |
| 3.6 | [Phase 3 acceptance](steps/3.6-phase-3-acceptance.md) |
| 4.1 | [Email outbox](steps/4.1-email-outbox.md) |
| 4.2 | [Email preferences and task emails](steps/4.2-email-preferences.md) |
| 4.3 | [Following a task's comments](steps/4.3-comment-following.md) |
| 4.4 | [Phase 4 acceptance](steps/4.4-phase-4-acceptance.md) |
| 5.1 | [Docker image and the app service](steps/5.1-docker-image.md) |
| 5.2 | [Phase 5 acceptance](steps/5.2-phase-5-acceptance.md) |

## Technologies

Brief notes (basics assumed):

- [venv and pip](technologies/venv-and-pip.md) — isolated Python packages
- [Docker Compose](technologies/docker-compose.md) — the local PostgreSQL, RustFS, and Mailpit containers, one-off containers
- [Docker image](technologies/docker-image.md) — Dockerfile and layers, `.dockerignore`, the start command, `exec` and stop signals, Gunicorn, WhiteNoise, Compose profiles
- [PostgreSQL](technologies/postgresql.md) — why this database and how Django connects to it

Detailed notes:

- [Django project structure](technologies/django-project.md) — project, apps, settings, URLs, `manage.py`
- [Settings from environment variables](technologies/env-settings.md) — `.env` and `python-dotenv`
- [Custom user model](technologies/custom-user-model.md) — `AbstractUser`, constraints, Django Admin
- [Migrations](technologies/migrations.md) — how model changes reach the database, data migrations with `RunPython`
- [pytest and pytest-django](technologies/pytest-django.md) — tests, the test database, fixtures, a fast password hasher, test coverage
- [Ruff](technologies/ruff.md) — linting and formatting
- [Views](technologies/django-views.md) — URLs, views, decorators, Post/Redirect/Get, messages and a context processor, 404 and 403, custom error pages, own middleware with `process_exception` and the `Referer` header, a page that fails after the return, declared HTTP methods on built-in views, checking every URL in a test
- [Templates](technologies/django-templates.md) — inheritance, template lookup, includes, autoescaping, CSRF, values for JavaScript, custom template tags, `format_html`, extending a block with `block.super`, dates in one format, `pluralize`
- [Static files and the theme](technologies/static-files-and-css.md) — `STATICFILES_DIRS`, CSS variables, light and dark theme with a toggle, 60/30/10, contrast, modal dialogs, a dialog that works without a script, loading a page into a dialog with `fetch`, status badges and `text-box`, media queries for narrow screens, a countdown before confirming, two columns with grid, `<details>`, visually hidden elements and specificity, a growing text area, loading scripts with `defer`, no inline scripts for a Content-Security-Policy
- [Forms](technologies/django-forms.md) — validation, service errors in forms, fields that depend on data, labels of model choices, two forms on one page
- [Authentication](technologies/django-auth.md) — password hashing, sessions, built-in auth views, reset links
- [Signed tokens](technologies/django-signing.md) — `django.core.signing` for email verification
- [Sending email](technologies/django-email.md) — HTML and plain-text versions, one layout with inline styles, `MAILERS` and SMTP, the Mailpit mail catcher, an outbox with `transaction.on_commit` and retries, `skip_locked`, management commands, email in tests
- [Transactions and row locks](technologies/django-transactions.md) — `atomic`, savepoints, `IntegrityError`, `select_for_update` and `of`, a joined row locked on purpose, lock order, a row the query does not find yet, one lock for a whole project and why not a lock service, testing a race
- [Models and relations](technologies/django-models.md) — `ForeignKey`, `on_delete`, `TextChoices`, multi-column and conditional constraints, NULL in check constraints, `JSONField`
- [QuerySets](technologies/django-querysets.md) — lazy queries, filtering across relations, N+1 and checking a whole page, sorting with `Case` and `nulls_last`, `Subquery` and `OuterRef`, `Prefetch` with a slice, custom QuerySets, `get_or_create`
- [Pagination](technologies/django-pagination.md) — `Paginator`, `get_page`, stable order, page links with `querystring`
- [Browser storage](technologies/browser-storage.md) — `localStorage`, `sessionStorage`, and cookies, why the server never trusts them, `location.replace`, an unsent comment draft and forgetting it on sign-in, one-time messages in the session, keys shared with Django Admin
- [Object storage](technologies/object-storage.md) — S3, buckets and keys, presigned URLs and the signed address, `django-storages` and `boto3`, `InMemoryStorage` in tests
- [Logging](technologies/logging.md) — loggers, levels, handlers, and filters, Django's loggers, console logs for Docker, no secrets in logs, including `runserver` request lines, a filter that never raises, testing logs
- [File uploads](technologies/file-uploads.md) — `multipart/form-data`, `request.FILES`, several files in one field, magic bytes and containers, macros in Office files, a hidden file input with a file list built by `DataTransfer`
