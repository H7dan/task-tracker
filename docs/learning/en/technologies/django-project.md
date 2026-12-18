# Django Project Structure

Django is a Python web framework. It receives an HTTP request, finds the code that handles it, talks to the database, and returns an HTML page. This note explains how the pieces of a Django project fit together.

## Project and apps

A Django **project** is the whole website. It consists of **apps**: Python packages that each own one area of the domain.

| Folder | Kind | Contents |
|---|---|---|
| `config/` | Project package | Settings, root URL routes, server entry points |
| `accounts/` | App | User model, account codes; later registration and sign-in |
| `projects/`, `tasks/`, `audit/` | Apps (later steps) | See [Architecture](../../../architecture.md#django-applications) |

An app becomes part of the project when it is listed in `INSTALLED_APPS`. Django then finds its models, migrations, admin registrations, and templates.

A typical app contains:

- `models.py` — database tables as Python classes;
- `migrations/` — the history of table changes ([Migrations](migrations.md));
- `admin.py` — how models look in Django Admin;
- `apps.py` — the app configuration (`AccountsConfig`);
- `tests/` — tests ([pytest-django](pytest-django.md));
- later: `views.py`, `urls.py`, `forms.py`, `templates/`, and `services.py` ([Architecture](../../../architecture.md#layers)).

## Settings

[config/settings.py](../../../../config/settings.py) is an ordinary Python module that Django reads once at start. The important settings:

| Setting | Meaning |
|---|---|
| `SECRET_KEY` | Signs sessions, CSRF tokens, and password reset links. Leaking it allows forging them |
| `DEBUG` | Shows detailed error pages. Must be `False` in production, because the pages expose code and settings |
| `ALLOWED_HOSTS` | Domain names the site answers to; protects against forged `Host` headers |
| `INSTALLED_APPS` | Built-in and project apps |
| `MIDDLEWARE` | Layers every request and response passes through (see below) |
| `ROOT_URLCONF` | Module with the root URL routes |
| `TEMPLATES` | How HTML templates are found; `APP_DIRS: True` searches each app's `templates/` folder |
| `DATABASES` | Database connection ([PostgreSQL](postgresql.md)) |
| `AUTH_USER_MODEL` | Which model represents users ([Custom user model](custom-user-model.md)) |
| `AUTH_PASSWORD_VALIDATORS` | Rules for new passwords: not similar to the username, minimum length, not a common password, not only digits |
| `USE_TZ`, `TIME_ZONE` | Times are stored in UTC and converted for display |
| `DEFAULT_AUTO_FIELD` | Primary key type for new models: 64-bit `BigAutoField` |
| `MAILERS` | Email delivery. Django 6.1 replaced `EMAIL_BACKEND` and the other `EMAIL_*` settings with it; the SMTP backend sends to Mailpit in development ([Sending email](django-email.md#backends-and-mailers)) |

Values that differ between machines come from environment variables ([Settings from environment](env-settings.md)).

## Middleware

Middleware is a chain of layers around every request. Going in, each layer can inspect or reject the request; going out, each can modify the response. Order matters: `AuthenticationMiddleware` needs the session, so it comes after `SessionMiddleware`.

- `SecurityMiddleware` — security headers and HTTPS redirects (configured at the public launch, see Innovations);
- `SessionMiddleware` — loads the session from the cookie;
- `CsrfViewMiddleware` — rejects form submissions without a valid CSRF token, which protects against requests forged by other sites;
- `AuthenticationMiddleware` — sets `request.user`;
- `MessageMiddleware` — one-time messages such as "Project created";
- `XFrameOptionsMiddleware` — forbids embedding pages in frames of other sites (clickjacking protection);
- `PostErrorMiddleware` — the project's own: returns to the page with an error dialog after a POST fails with 403 or 404 ([Views](django-views.md#own-middleware)).

## URLs

[config/urls.py](../../../../config/urls.py) maps URL paths to views. It has `admin/` and `include("accounts.urls")` under `accounts/`; later apps add similar lines, so each app owns its own routes. How a request travels from a URL to a view is explained in [Views](django-views.md).

## Entry points

- [manage.py](../../../../manage.py) — runs commands: `runserver`, `migrate`, `makemigrations`, `createsuperuser`, `shell`, `check`. It sets `DJANGO_SETTINGS_MODULE=config.settings` first.
- [config/wsgi.py](../../../../config/wsgi.py) and [config/asgi.py](../../../../config/asgi.py) — entry points for production servers (WSGI for classic synchronous servers, ASGI for asynchronous ones). The development server does not need them.

`runserver` is for development only: it reloads on code changes but is neither fast nor secure enough for production.

## Useful commands

```powershell
.\.venv\Scripts\python manage.py check          # find configuration problems
.\.venv\Scripts\python manage.py shell          # Python shell with models imported
.\.venv\Scripts\python manage.py diffsettings   # settings that differ from Django defaults
```

## Further reading

- Official tutorial: https://docs.djangoproject.com/en/6.1/intro/tutorial01/
- Settings reference: https://docs.djangoproject.com/en/6.1/ref/settings/
