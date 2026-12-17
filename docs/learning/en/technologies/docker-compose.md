# Docker Compose

Docker Compose starts containers described in a YAML file. Here it runs PostgreSQL, the RustFS file storage, and the Mailpit mail catcher; Django runs from the venv.

## What [compose.yaml](../../../../compose.yaml) does

- `image: postgres:18` — the official PostgreSQL 18 image.
- `environment` — `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` create the database and user on first start. The values come from `.env`: Compose reads a `.env` file in the project folder automatically, so Django and the container share one source of settings.
- `ports: "${POSTGRES_PORT:-5432}:5432"` — publishes the container port on the host. `:-5432` means "use 5432 when the variable is not set". Change `POSTGRES_PORT` if 5432 is already taken by a local PostgreSQL.
- `volumes: postgres-data:/var/lib/postgresql` — a named volume keeps data when the container is removed. PostgreSQL 18 images store data under a versioned subfolder of this path, so the volume is mounted one level higher than in older guides.
- `healthcheck` with `pg_isready` — Docker repeatedly asks PostgreSQL whether it accepts connections. `$$` escapes `$`, so the variable is expanded inside the container and not by Compose.
- `storage` — RustFS, the [object storage](object-storage.md) server. Its keys come from `S3_ACCESS_KEY` and `S3_SECRET_KEY` in `.env`, files live in the `storage-data` volume, and its healthcheck asks `/health/ready`.
- `mailpit` — the [mail catcher](django-email.md#mailpit): SMTP on port 1025, the web page with the caught emails on 8025. It keeps emails in memory, so a restart empties it. The image has its own healthcheck, so `--wait` waits for it too.

## One-off containers

Most services run forever. `storage-init` does one job and exits: it creates the bucket with the AWS CLI.

- `depends_on` with `condition: service_healthy` starts it only after the `storage` healthcheck passes, so the server is ready to accept the request.
- `entrypoint: ["sh", "-c"]` runs the `command` as a shell line, which allows `||`: `head-bucket ... || create-bucket ...` creates the bucket only when it does not exist yet. A job that can be repeated without changing the result is called **idempotent**; this one runs on every `docker compose up`.
- The container stays in the `Exited (0)` state afterwards. `docker compose ps -a` shows it, and `docker compose logs storage-init` shows what it did.

## Commands

```powershell
docker compose up -d --wait   # start in the background and wait until healthy
docker compose ps             # status (-a also shows exited one-off containers)
docker compose logs db        # database logs
docker compose stop           # stop, keep data
docker compose down -v        # remove containers AND data volumes (clean database and files)
```

`--wait` relies on the healthcheck: without it, `migrate` could run before PostgreSQL is ready. A container without a healthcheck counts as ready as soon as it starts, so `--wait` does not wait for `storage-init` to finish; the bucket appears a few seconds later.

Because `.env` is read by Compose, a `$` inside a value is treated as a variable. That is why the README asks for a secret key without `$`.
