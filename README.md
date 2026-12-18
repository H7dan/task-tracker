# Task Manager

A project-based task manager built with Django and PostgreSQL.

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

Implementation follows the phases.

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

`docker compose up` also runs `storage-init`, a one-off container that creates the bucket
`S3_BUCKET` if it is missing and exits; `--wait` does not wait for it, so the bucket appears a
few seconds later. The storage console is at http://localhost:9001/rustfs/console/index.html,
signed in with `S3_ACCESS_KEY` and `S3_SECRET_KEY`. Tests use in-memory file storage,
so they do not need RustFS.

Every email the application sends arrives in Mailpit at http://localhost:8025; none leaves
the computer. An email that could not be sent, for example while Mailpit was stopped, waits in
the outbox; send it again with `.\.venv\Scripts\python manage.py send_pending_emails`. Tests
keep emails in memory, so they do not need Mailpit.

Generate a secret key without `$`, because Docker Compose treats `$` in `.env` as a variable:
`.\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(50))"`.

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

## Run in Docker

The whole application can run in Docker next to the development services, from the same `.env`:

```powershell
docker compose --profile app up --build
```

Open http://127.0.0.1:8000. Stop `runserver` first, because both use port 8000. The container
applies migrations on start, then runs Gunicorn; a background loop in it sends waiting emails
from the outbox every 5 minutes. `docker compose logs app` shows its logs, including unexpected
errors. Plain `docker compose up` still starts only the development services.

Inside Docker the application reaches file storage at `http://storage:9000`, while presigned
file URLs are signed for `S3_PUBLIC_URL`, which must be the address browsers reach storage at
(`http://localhost:9000`, set in `compose.yaml`).

This setup is for a local computer. A public server needs the items of the public launch in
[Innovations](docs/innovations/README.md), including moving the outbox loop to its own service.
