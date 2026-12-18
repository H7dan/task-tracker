# Docker image, Gunicorn, and WhiteNoise

Step 5.1 packages the application as a Docker image, so it runs in a container next to the development services. The rules are in [Docker image](../../../architecture.md#docker-image-phase-5).

## Dockerfile and layers

A [Dockerfile](../../../../Dockerfile) is a recipe for an **image**: a read-only file system with Python, the dependencies, and the code. A **container** is a running copy of an image.

- `FROM python:3.13-slim` starts from an official image with Python on a small Debian.
- Every `RUN`, `COPY`, and `ENV` adds a **layer**. Docker caches layers and rebuilds only from the first changed one. That is why `requirements.txt` is copied and installed before the code: changing a view rebuilds only the last layers, not `pip install`.
- `ENV PYTHONUNBUFFERED=1` makes Python write logs at once, so `docker compose logs` shows them without delay.
- A variable written before a command, `DJANGO_SECRET_KEY=build-only python manage.py collectstatic`, exists only for that command. Settings require these variables on import, but `collectstatic` never uses their values, and they are not stored in the image.
- `USER app` runs the container as a user without root rights: a bug in the application cannot change system files of the container.

## .dockerignore

`COPY . .` copies the whole project folder, except what [.dockerignore](../../../../.dockerignore) lists. Everything copied stays in an image layer, and anyone with the image can read it. So `.env`, local notes with passwords, the virtual environment, and caches are kept out. The code review of step 5.1 found that `.claude` and `CLAUDE.local.md` were missing from the list: check what got in with `docker compose exec app ls -a /app`.

## The start command and signals

`CMD` is the command a container runs. Here it is a small shell script in one line:

```sh
python manage.py migrate --noinput || exit 1
(while true; do sleep 300; python manage.py send_pending_emails; done) &
exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 3
```

- `|| exit 1` stops the container when migrations fail, instead of serving pages from a wrong schema.
- `( ... ) &` runs the loop in the background; the shell goes on at once.
- `exec` replaces the shell with Gunicorn, which becomes process 1. `docker compose stop` sends its stop signal (SIGTERM) to process 1; without `exec` the shell would get it and Gunicorn would be killed after a timeout instead of finishing its requests.
- Only process 1 gets the signal. When Gunicorn exits, Docker kills every other process of the container at once (SIGKILL, which cannot be caught), including the outbox loop. A loop killed in the middle of a send can send that email again on the next start ([Email](../../../architecture.md#email)).

## Gunicorn

`runserver` is a development server: one process, reloading on changes, not built for load. **Gunicorn** is an application server for production. It imports the WSGI application from [config/wsgi.py](../../../../config/wsgi.py) and starts several **worker** processes (`--workers 3`), each handling one request at a time, so a slow request does not block the others. `--bind 0.0.0.0:8000` listens on all interfaces inside the container; `0.0.0.0` is needed, because Docker forwards the port from outside the container.

## WhiteNoise

With `DEBUG` off Django does not serve static files: `runserver` serves them only in development. **WhiteNoise** is a middleware that serves them from `STATIC_ROOT`, the folder `collectstatic` fills from every `static/` folder. It stands right after `SecurityMiddleware`, so static requests skip sessions and authentication. In development `STATIC_ROOT` does not exist and WhiteNoise warns about it; tests silence that warning in [pyproject.toml](../../../../pyproject.toml).

## Compose profiles

A service with `profiles: [app]` in [compose.yaml](../../../../compose.yaml) starts only when its profile is named: `docker compose up` starts the development services, `docker compose --profile app up --build` adds the application. `--build` rebuilds the image when the code changed. `depends_on` with `condition: service_healthy` waits for the health checks of PostgreSQL and storage before starting the application. `"127.0.0.1:8000:8000"` publishes the port only on this computer, not to the local network.

Inside the Compose network services find each other by name: the application connects to `db:5432`, `storage:9000`, and `mailpit:1025`. These addresses are set in `environment`, which wins over `env_file`.

Compose names a project after its folder, and the names of containers and volumes start with it: `task-tracker-db-1`, `task-tracker_postgres-data`. A clone in another folder therefore gets its own empty volumes, which is how step 5.2 checked migrations on an empty database. `docker compose down` removes the containers and keeps the volumes; `down -v` deletes the volumes too, with their data.
