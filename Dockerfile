# Application image; rules are in docs/architecture.md#docker-image-phase-5.
FROM python:3.13-slim

# No .pyc files in the image; logs reach Docker at once instead of sitting in a buffer.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so code changes reuse this cached layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Settings read these on import; the placeholders exist only for this build command.
RUN DJANGO_SECRET_KEY=build-only POSTGRES_DB=build POSTGRES_USER=build POSTGRES_PASSWORD=build \
    python manage.py collectstatic --noinput

RUN useradd --create-home --shell /usr/sbin/nologin app
USER app

EXPOSE 8000

# Migrations in the foreground (a failure stops the container), then the outbox loop in the
# background, then Gunicorn replaces the shell to receive Docker's stop signal.
CMD ["sh", "-c", "python manage.py migrate --noinput || exit 1; (while true; do sleep 300; python manage.py send_pending_emails; done) & exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 3"]
