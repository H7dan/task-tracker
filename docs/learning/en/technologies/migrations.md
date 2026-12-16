# Migrations

A **migration** is a Python file that describes one change to the database structure: create a table, add a column, add a constraint. Migrations let the database follow the models step by step, on every machine, in the same order.

## The cycle

1. Change a model in `models.py`.
2. `python manage.py makemigrations` compares the models with the existing migrations and writes a new file, for example `0002_...py`. It does not touch the database.
3. Read the generated file and commit it together with the model change.
4. `python manage.py migrate` applies unapplied migrations to the database. Django records applied migrations in the `django_migrations` table, so each one runs once.

## Reading [0001_initial.py](../../../../accounts/migrations/0001_initial.py)

- `initial = True` — the first migration of the app.
- `dependencies = [("auth", "0012_...")]` — run after this `auth` migration, because the user model references the `auth` tables for groups and permissions.
- `operations = [migrations.CreateModel(...)]` — create the `accounts_user` table. Fields inherited from `AbstractUser` appear here too, since they are columns of the same table.
- `options` contains the email index and the `verified_email_not_empty` constraint.
- `default=accounts.account_codes.generate_account_code` — migrations store a reference to the function, so the function must not be renamed or moved without updating them.

Table names are `<app>_<model>` in lowercase: `accounts_user`.

## Useful commands

```powershell
.\.venv\Scripts\python manage.py showmigrations                       # applied [X] and pending [ ]
.\.venv\Scripts\python manage.py sqlmigrate accounts 0001              # the SQL a migration runs
.\.venv\Scripts\python manage.py makemigrations --check --dry-run      # fail if a model change has no migration
```

`makemigrations --check --dry-run` is part of the pre-commit checks in the [README](../../../../README.md): it catches a model change committed without its migration.

## Rules of thumb

- Never edit a migration that has already been applied somewhere else (another machine, production). Write a new one instead.
- Migrations are generated code, so Ruff skips them (`extend-exclude` in [pyproject.toml](../../../../pyproject.toml)).
- Data changes (filling a new column for existing rows) use `migrations.RunPython`; see [Data migrations](#data-migrations).
- To start over locally with an empty database: `docker compose down -v`, `docker compose up -d --wait`, `migrate`.

## Data migrations

Most migrations change the **schema**: tables, columns, constraints. A **data migration** changes the **rows**. Django runs ordinary Python for it with `migrations.RunPython(forward, backward)`.

Adding a required column to a table with rows is the typical case. `ALTER TABLE … ADD COLUMN number integer NOT NULL` fails, because the existing rows would have no value. [projects/migrations/0003_membership_number.py](../../../../projects/migrations/0003_membership_number.py) does it in three stages:

1. `AddField(..., null=True)` — the column appears, empty in every row;
2. `RunPython(number_memberships)` — Python fills it;
3. `AlterField(...)` without `null=True`, then `AddConstraint` — now every row has a value, so `NOT NULL` and the unique constraint apply.

Inside the function, models come from `apps.get_model("projects", "ProjectMembership")`, not from an import. The migration must see the model **as it was at this point of the history**: a later step may add fields that do not exist yet in this migration's database.

The second argument is the reverse operation for `migrate projects 0002`. `RunPython.noop` means "nothing to undo": the column is dropped by reversing `AddField` anyway.

`makemigrations` cannot write data steps, so these migrations are written by hand. [accounts/migrations/0003_first_name_without_default.py](../../../../accounts/migrations/0003_first_name_without_default.py) is a smaller example: it changes the field default and clears the old `Anonymous` names with one `update()`.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/migrations/
