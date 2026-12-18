"""Django settings. Secrets and environment-specific values come from environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Local development reads variables from an uncommitted .env file;
# real environment variables take precedence.
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes")


SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = env_bool("DJANGO_DEBUG")
ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h]


# The applications of this project; also the loggers whose warnings are kept (LOGGING).
PROJECT_APPS = ["accounts", "projects", "audit", "tasks", "comments", "notifications"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    *PROJECT_APPS,
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serves collected static files when DEBUG is off (Docker); runserver serves them otherwise.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # After MessageMiddleware and AuthenticationMiddleware: it adds a message and reads the user.
    "config.errors.PostErrorMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Project-wide templates such as base.html.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.errors.split_messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["POSTGRES_DB"],
        "USER": os.environ["POSTGRES_USER"],
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"

# Projects do not exist yet (step 1.3), so users land on their profile.
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "project_list"
LOGOUT_REDIRECT_URL = "login"

# Flash messages name members and emails, so they wait in the session on the server
# instead of a readable cookie (Architecture: Browser storage).
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
# The locale's formats win over DATE_FORMAT in settings, so the site's own date formats live
# in a format module: config/formats/en/formats.py.
FORMAT_MODULE_PATH = "config.formats"


STATIC_URL = "static/"
# Project-wide assets such as css/site.css; app assets would live in <app>/static/.
STATICFILES_DIRS = [BASE_DIR / "static"]
# Filled by collectstatic while the Docker image is built.
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded files go to S3-compatible storage (RustFS locally) and are served by presigned URLs.
STORAGES = {
    "default": {
        "BACKEND": "comments.storage.PublicUrlS3Storage",
        "OPTIONS": {
            "endpoint_url": os.environ.get("S3_ENDPOINT_URL"),
            # Address browsers reach storage at, when it differs from endpoint_url (Docker).
            "public_url": os.environ.get("S3_PUBLIC_URL", ""),
            "access_key": os.environ.get("S3_ACCESS_KEY"),
            "secret_key": os.environ.get("S3_SECRET_KEY"),
            "bucket_name": os.environ.get("S3_BUCKET"),
            "querystring_expire": int(os.environ.get("S3_QUERYSTRING_EXPIRE", "3600")),
            # RustFS supports only path-style URLs: http://host:9000/<bucket>/<key>.
            "addressing_style": "path",
            "signature_version": "s3v4",
            "region_name": "us-east-1",
        },
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


# Email goes over SMTP: to Mailpit in development (compose.yaml), to a mail provider in
# production. The defaults are Mailpit's; tests switch to the in-memory backend themselves.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": os.environ.get("EMAIL_HOST", "localhost"),
            "port": int(os.environ.get("EMAIL_PORT", "1025")),
            "username": os.environ.get("EMAIL_HOST_USER", ""),
            "password": os.environ.get("EMAIL_HOST_PASSWORD", ""),
            "use_tls": env_bool("EMAIL_USE_TLS"),
            # Emails are sent right after the commit within the request, so a hanging mail
            # server must not hang the page; the outbox retries the email later.
            "timeout": int(os.environ.get("EMAIL_TIMEOUT", "10")),
        },
    },
}
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Task Manager <noreply@localhost>")

# Services have no request to build absolute links in emails from, so the base URL is configured.
SITE_URL = os.environ.get("SITE_URL", "http://127.0.0.1:8000").rstrip("/")


# Logs go to the console (stderr), where Docker collects them (Architecture: Error handling).
# Expected errors are not logged: django.request writes 404 and 403 as warnings, so it keeps
# only errors, which are the unexpected ones (500).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "filters": {
        "hide_url_secrets": {"()": "config.log_filters.HideUrlSecrets"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "filters": ["hide_url_secrets"],
        },
    },
    "loggers": {
        # propagate=False: Django's own "django" logger would print the record a second time.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        # runserver's request lines; through the console handler, whose filter masks URL tokens.
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
        **{app: {"handlers": ["console"], "level": "WARNING"} for app in PROJECT_APPS},
    },
}
