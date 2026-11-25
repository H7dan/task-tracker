# Docker Compose

Docker Compose starts containers described in a YAML file. Here it runs only PostgreSQL; Django runs from the venv.

## What [compose.yaml](../../../../compose.yaml) does

- `image: postgres:18` — the official PostgreSQL 18 image.
- `environment` — `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` create the database and user on first start. The values come from `.env`: Compose reads a `.env` file in the project folder automatically, so Django and the container share one source of settings.
- `ports: "${POSTGRES_PORT:-5432}:5432"` — publishes the container port on the host. `:-5432` means "use 5432 when the variable is not set". Change `POSTGRES_PORT` if 5432 is already taken by a local PostgreSQL.
- `volumes: postgres-data:/var/lib/postgresql` — a named volume keeps data when the container is removed. PostgreSQL 18 images store data under a versioned subfolder of this path, so the volume is mounted one level higher than in older guides.
- `healthcheck` with `pg_isready` — Docker repeatedly asks PostgreSQL whether it accepts connections. `$$` escapes `$`, so the variable is expanded inside the container and not by Compose.

## Commands

```powershell
docker compose up -d --wait   # start in the background and wait until healthy
docker compose ps             # status
docker compose logs db        # database logs
docker compose stop           # stop, keep data
docker compose down -v        # remove container AND data volume (clean database)
```

`--wait` relies on the healthcheck: without it, `migrate` could run before PostgreSQL is ready.

Because `.env` is read by Compose, a `$` inside a value is treated as a variable. That is why the README asks for a secret key without `$`.
