# Task Manager

A project-based task manager built with Django and PostgreSQL. Users create projects, invite
members with roles, and move tasks through a development and testing workflow. Pages are
rendered on the server with Django templates, with small plain JavaScript files for
convenience features.

## Features

- **Accounts.** Registration, sign-in, password reset by email, a profile with email
  confirmation and notification settings.
- **Projects and members.** Create, edit, close, and reopen a project; transfer ownership;
  invite users and accept invitations; members can leave or be removed. Each member has one or
  more roles: project admin, manager, task creator, developer, tester, observer. Permissions
  come from roles and are checked on every page and action.
- **Tasks and workflow.** Tasks have a priority and a status: Draft → To do → In progress →
  Ready for testing → Testing → Production → Closed, with Rework when testing fails and
  reopening of production or closed tasks. Developers and testers take tasks from shared pools
  or are assigned by a manager. The task list has filters (my tasks, all, each pool,
  completed). When a member leaves a project, their tasks are released back to the pools.
- **Comments and files.** Comments on tasks, files on tasks and comments (up to 5 files of
  10 MB each; images, PDF, text, and Office formats; the file content is checked against its
  extension). Files are kept in S3-compatible storage and opened by short-lived signed links.
  Members can follow a task to get its updates.
- **Email notifications.** Invitations, assignments, tasks ready for testing or returned to
  rework, new comments, a member leaving, and email confirmation. Emails are written to an
  outbox in the database first, so an email that could not be sent is retried later.
- **Audit log.** Every change to projects, memberships, roles, tasks, comments, and files is
  recorded with who did it and when. Members with the full-audit permission see the whole
  project log; other members see task events and events about themselves.

## Tech stack

- Python 3.13, Django 6.1, PostgreSQL 18
- RustFS (S3-compatible file storage) through boto3 and django-storages
- Mailpit to catch outgoing email in development
- Gunicorn and WhiteNoise in the Docker image
- pytest, pytest-django, pytest-cov, and Ruff for tests and code style
- Docker Compose for the database, storage, mail server, and the application

## Project structure

```text
config/          settings, root URLs, shared error pages and logging filters
accounts/        users, registration, profile, email confirmation, invitations list
projects/        projects, memberships, roles and permissions, invitations
tasks/           tasks, workflow transitions, pools, filters
comments/        comments, file attachments and their storage, task following
notifications/   email outbox and the send_pending_emails command
audit/           audit events and the project audit log page
templates/       base layout, error pages, shared email templates
static/          site CSS and small JavaScript helpers
docs/            requirements, data model, architecture, phase plans, learning notes
```

The main apps (`projects`, `tasks`, `comments`) split their code the same way: `models.py`
(data), `access.py` (who may do what), `selectors.py` (reading data the user may see), `services.py` (changes, audit events,
and emails in one transaction), `views.py` (HTTP), and `tests/`.

## Run in Docker

Requires Docker. Commands are for PowerShell.

```powershell
Copy-Item .env.example .env       # then set DJANGO_SECRET_KEY
docker compose --profile app up --build
```

Generate a secret key without `$`, because Docker Compose treats `$` in `.env` as a variable:
`python -c "import secrets; print(secrets.token_urlsafe(50))"`.

Open http://127.0.0.1:8000 and register an account. Every email the application sends
arrives in Mailpit at http://localhost:8025; none leaves the computer.

The container applies migrations on start, then runs Gunicorn; a background loop in it sends
waiting emails from the outbox every 5 minutes. `docker compose logs app` shows its logs,
including unexpected errors. Plain `docker compose up` starts only the development services
(PostgreSQL, RustFS, Mailpit), without the application.

Inside Docker the application reaches file storage at `http://storage:9000`, while presigned
file URLs are signed for `S3_PUBLIC_URL`, which must be the address browsers reach storage at
(`http://localhost:9000`, set in `compose.yaml`).

This setup is for a local computer. A public server needs the items of the public launch in
[Innovations](docs/innovations/README.md), including moving the outbox loop to its own service.

## Local development

Requires Python 3.13 and Docker. Commands are for PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env       # then set DJANGO_SECRET_KEY
docker compose up -d --wait       # PostgreSQL, RustFS file storage, and Mailpit
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py runserver
```

Stop the `app` container first if it is running, because both use port 8000.

`docker compose up` also runs `storage-init`, a one-off container that creates the bucket
`S3_BUCKET` if it is missing and exits; `--wait` does not wait for it, so the bucket appears a
few seconds later. The storage console is at http://localhost:9001/rustfs/console/index.html,
signed in with `S3_ACCESS_KEY` and `S3_SECRET_KEY`.

An email that could not be sent, for example while Mailpit was stopped, waits in the outbox;
send it again with `.\.venv\Scripts\python manage.py send_pending_emails`.

## Tests and checks

Tests need PostgreSQL from `docker compose up -d --wait`. They use in-memory file storage and
keep emails in memory, so they do not need RustFS or Mailpit.

Checks before each commit:

```powershell
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
.\.venv\Scripts\pytest
.\.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Test coverage report, which lists the lines no test runs (settings in `pyproject.toml`;
`--cov-report=html` writes a browsable report to `htmlcov/`):

```powershell
.\.venv\Scripts\pytest --cov
```

## Documentation

- [Documentation guide](docs/documentation-guide.md)
- [Implementation phases](docs/phases.md)
- [Product requirements](docs/requirements.md)
- [Roles and task workflow](docs/roles-and-workflow.md)
- [Data model](docs/data-model.md)
- [Architecture](docs/architecture.md)
- [Open questions](docs/open-questions/README.md)
- [Innovations](docs/innovations/README.md) — deferred features by importance
- Learning notes: [English](docs/learning/en/README.md), [Russian](docs/learning/ru/README.md) — what was built and how it works
- Phase 1 low-level design: [models](docs/low-level/phase-1/models.md), [permissions](docs/low-level/phase-1/permissions.md), [services](docs/low-level/phase-1/services.md), [pages](docs/low-level/phase-1/pages.md)
- Phase 2 low-level design: [models](docs/low-level/phase-2/models.md), [permissions](docs/low-level/phase-2/permissions.md), [services](docs/low-level/phase-2/services.md), [pages](docs/low-level/phase-2/pages.md)
- Phase 3 code inventory: [URLs, errors, templates, scripts, styles, stored data](docs/low-level/phase-3/audit.md)
- Phase 4 low-level design: [models](docs/low-level/phase-4/models.md), [permissions](docs/low-level/phase-4/permissions.md), [services](docs/low-level/phase-4/services.md), [pages](docs/low-level/phase-4/pages.md)
- Phase 5 Docker image: [image, app service, settings](docs/low-level/phase-5/containers.md)
