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

Implementation follows the phases.

## Local development

Requires Python 3.13 and Docker. Commands are for PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env       # then set DJANGO_SECRET_KEY
docker compose up -d --wait       # PostgreSQL
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py runserver
```

Generate a secret key without `$`, because Docker Compose treats `$` in `.env` as a variable:
`.\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(50))"`.

Checks before each commit:

```powershell
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
.\.venv\Scripts\pytest
.\.venv\Scripts\python manage.py makemigrations --check --dry-run
```
