# Phase 5: Docker image

Phase 5 adds no models, permissions, services, or pages, so its low-level documentation is this one file: the image, the `app` service, and the settings they need. Tool choices are in [Docker image](../../architecture.md#docker-image-phase-5); the phase scope is in [Implementation phases](../../phases.md#phase-5-docker-image).

## Image

`Dockerfile` in the repository root:

- based on `python:3.13-slim`, with `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1`, so logs reach Docker at once;
- installs `requirements.txt`, which gains `gunicorn` and `whitenoise` at their latest versions; the development tools in it are installed too, to keep one dependency file;
- copies the code and runs `collectstatic` while building, with placeholder values for the environment variables that settings require (`DJANGO_SECRET_KEY`, `POSTGRES_*`), because settings read them on import; the placeholders are never used at run time;
- runs as a user without root rights;
- exposes port 8000 and starts with the start command below.

`.dockerignore` keeps out `.env` and its variants, `.venv`, `.git`, `.worklog`, local Claude Code files (`.claude`, `CLAUDE.md`, `CLAUDE.local.md`), caches (`__pycache__`, `.pytest_cache`, `.ruff_cache`, `.coverage`, `htmlcov`), local `staticfiles` and `media`, and `docs`.

## Start command

The steps run in this order, and the container stops if migrations fail:

1. `python manage.py migrate --noinput`.
2. A background loop: wait 5 minutes, run `python manage.py send_pending_emails`, repeat. A failed run does not end the loop; its errors are logged by the command.
3. `exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 3`, so Gunicorn replaces the shell and receives Docker's stop signal.

In shell, `a && (loop) & b` sends both `a` and the loop to the background, so Gunicorn would start before the migrations end; the command keeps `migrate` in the foreground.

## Settings

- `whitenoise.middleware.WhiteNoiseMiddleware` right after `SecurityMiddleware`, and `STATIC_ROOT = BASE_DIR / "staticfiles"`, filled by `collectstatic` in the image. The static files storage stays `StaticFilesStorage`, so templates and tests need no manifest of hashed names. Development with `runserver` keeps working without `collectstatic`.
- `S3_PUBLIC_URL`: when set, presigned URLs are signed for this address instead of `S3_ENDPOINT_URL`. A storage class in [comments/storage.py](../../../comments/storage.py) extends `S3Storage`: uploads and deletions go through `S3_ENDPOINT_URL`, `url()` signs with a second client for `S3_PUBLIC_URL`. Signing needs no network request. `.env.example` gets the variable, empty, with a comment.
- `staticfiles` is added to `.gitignore`.

## The `app` service

In `compose.yaml`, under the profile `app`:

| Setting | Value |
|---|---|
| `build` | `.` |
| `env_file` | `.env` |
| `environment` | `DJANGO_DEBUG=false`, `POSTGRES_HOST=db`, `POSTGRES_PORT=5432`, `S3_ENDPOINT_URL=http://storage:9000`, `S3_PUBLIC_URL=http://localhost:9000`, `EMAIL_HOST=mailpit`, `EMAIL_PORT=1025` |
| `ports` | `127.0.0.1:8000:8000`, reachable from this computer only, so `SITE_URL` and the links in emails stay `http://127.0.0.1:8000`; `runserver` must be stopped first |
| `depends_on` | `db` and `storage` healthy, `storage-init` completed successfully, `mailpit` started |
| `restart` | `unless-stopped` |

`DJANGO_ALLOWED_HOSTS` from `.env` already allows `localhost` and `127.0.0.1`. With `DEBUG` off, an unexpected error shows the 500 page and is logged to the console ([Error handling](../../architecture.md#error-handling)); `docker compose logs app` shows it.

## README

A "Run in Docker" section after "Local development": the command `docker compose --profile app up --build`, the address http://127.0.0.1:8000, that `runserver` must be stopped first, that the outbox loop sends waiting emails every 5 minutes, that `S3_PUBLIC_URL` must be the address browsers reach storage at, and that a public server needs the items of the public launch ([Innovations](../../innovations/README.md)), including moving the loop to its own service.

## Tests

- The storage class signs URLs for `S3_PUBLIC_URL` when it is set and for `S3_ENDPOINT_URL` when it is empty.

The image, the start command, and WhiteNoise are checked by hand in the running containers: in step 5.1 and again from a clean clone in the acceptance step 5.2.
