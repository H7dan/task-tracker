# Learning Notes

These notes explain what has been built and how the technologies behind it work. They are for studying the code, not for looking up rules: business rules live in the documents listed in the [Documentation guide](../../documentation-guide.md).

Russian translation: [learning/ru](../ru/README.md).

## How to read

1. Read the step notes in order. Each one says what was built and links to the technologies it uses.
2. Open a technology note the first time a step links to it.
3. Run the commands from "Check it yourself" and answer the self-check questions before moving on.

## Steps

| Step | Note |
|---|---|
| 1.1 | [Project skeleton](steps/1.1-project-skeleton.md) |

## Technologies

Brief notes (basics assumed):

- [venv and pip](technologies/venv-and-pip.md) — isolated Python packages
- [Docker Compose](technologies/docker-compose.md) — the local PostgreSQL container
- [PostgreSQL](technologies/postgresql.md) — why this database and how Django connects to it

Detailed notes:

- [Django project structure](technologies/django-project.md) — project, apps, settings, URLs, `manage.py`
- [Settings from environment variables](technologies/env-settings.md) — `.env` and `python-dotenv`
- [Custom user model](technologies/custom-user-model.md) — `AbstractUser`, constraints, Django Admin
- [Migrations](technologies/migrations.md) — how model changes reach the database
- [pytest and pytest-django](technologies/pytest-django.md) — tests and the test database
- [Ruff](technologies/ruff.md) — linting and formatting
