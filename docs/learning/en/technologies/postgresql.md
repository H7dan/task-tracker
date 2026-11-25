# PostgreSQL

PostgreSQL stores all application data. It runs in Docker (see [Docker Compose](docker-compose.md)).

## Why PostgreSQL

The project relies on features that SQLite does not fully provide:

- row locking with `SELECT ... FOR UPDATE` for concurrent task claiming and status changes ([Architecture](../../../architecture.md#transactions-and-locking));
- conditional constraints, such as "only one open invitation per project and user";
- reliable behavior with many simultaneous connections.

## How Django connects

- `DATABASES` in [config/settings.py](../../../../config/settings.py) uses the `django.db.backends.postgresql` engine. Connection values come from environment variables.
- The engine talks to PostgreSQL through the **psycopg 3** driver (the `psycopg` package). Django code never uses it directly; the ORM translates queries into SQL.
- In tests, pytest-django creates a separate database named `test_<name>` and deletes it afterwards (see [pytest-django](pytest-django.md)).

## Looking inside

```powershell
docker compose exec db psql -U task_tracker -d task_tracker
```

Useful `psql` commands: `\dt` lists tables, `\d accounts_user` shows the user table with its constraints and indexes, `\q` exits.
