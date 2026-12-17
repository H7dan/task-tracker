# Logging

A log is the application's diary for its operators: what went wrong, where, and when. Users never see it. Python has a standard `logging` module, and Django configures it from the `LOGGING` setting.

## Four parts

```python
import logging

logger = logging.getLogger(__name__)  # "comments.services"
logger.warning("Storage is slow.")
```

- A **logger** is a named source of records. Names form a tree by dots: `django.security.csrf` is a child of `django.security`, which is a child of `django`. A module usually takes `__name__`, so the logger is named after the module.
- A **level** says how serious a record is: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. A logger with level `WARNING` drops `DEBUG` and `INFO` records.
- A **handler** decides where records go: `StreamHandler` writes to a stream, by default standard error (stderr); others write to files or send email.
- A **formatter** turns a record into a line of text, for example `{asctime} {levelname} {name}: {message}`.

A **filter** can also be attached to a handler: it sees every record before it is written and can change it or drop it.

**Propagation**: after its own handlers, a logger passes the record to its parent's handlers, up to the root. `"propagate": False` stops that, so a record is not printed twice by a parent's handler.

## Django's logging

Django logs through its own loggers. Three matter here:

- `django.request` logs every failed request: a 500 as `ERROR` with the traceback, and a 404 or 403 as `WARNING`.
- `django.security` logs security events: `django.security.csrf` a failed CSRF check, `django.security.DisallowedHost` a request for an unknown host name.
- `django.server` is the development server, `runserver`: one `INFO` record per request with its request line, status, and size, such as `"GET /projects/ HTTP/1.1" 200 2424`.

Without a `LOGGING` setting, Django prints these records only with `DEBUG = True`. With `DEBUG = False` it sends errors only by email to `ADMINS`, and with an empty `ADMINS` they are lost.

## The project's configuration

`LOGGING` in [config/settings.py](../../../../config/settings.py) is a dictionary for `logging.config.dictConfig()`:

- one `console` handler, a `StreamHandler` to stderr: Docker collects what a container writes to stdout and stderr, so no log files are needed;
- `django.request` at `ERROR`: only unexpected errors. 404 and 403 are `WARNING` records, so they are dropped; they are expected answers, and logging them would hide real errors in noise;
- `django.security` at `WARNING`;
- `django.server` at `INFO`, through the same handler, so its request lines pass the filter below. Django's own default prints them in colour through a separate handler that has no filter;
- the project's applications at `WARNING`, listed once in `PROJECT_APPS`, which `INSTALLED_APPS` also uses.

`"disable_existing_loggers": False` keeps the loggers that libraries created before the setting was applied.

## No secrets in logs

Logs are read by more people and kept longer than the database, so they must not hold passwords, tokens, or personal data. Django writes the request path into its records, for example `Forbidden (CSRF cookie not set.): /accounts/verify-email/<token>/`. The email verification token is signed but not encrypted: anyone can decode the email inside it.

The filter `HideUrlSecrets` in [config/log_filters.py](../../../../config/log_filters.py) sits on the console handler. It looks at every text argument of a record word by word, because a path can stand alone (`/accounts/verify-email/<token>/`) or inside a request line (`GET /accounts/verify-email/<token>/?a=1 HTTP/1.1`). For each word that starts with `/` it:

1. cuts off the query string, because `resolve()` matches the path alone;
2. asks `resolve()` which URL pattern matches; when none does, it tries the path with a `/` added, because Django redirects `/verify-email/<token>` to the URL with the slash and `runserver` logs both requests;
3. replaces every path segment equal to the `token` or `uidb64` value with `***`.

A filter must never raise. `logging` catches errors of a handler's `emit()`, which writes the record, but not of its filters, so an exception in a filter escapes from the `logger.error(...)` call itself. With a broken import in the URL configuration, `resolve()` fails with that very error while Django logs it, and the real error would be lost. The filter therefore catches any exception of `resolve()` and keeps only the first segment of the path, `/accounts/***`: without the URL pattern it cannot tell which segment is a secret.

It lives in its own module because Django configures logging before the applications are loaded, and a module that imports models could not be loaded that early.

The filter only helps when the logged text has no personal data in its own words. A failed upload is therefore logged with its storage key, `projects/<id>/tasks/<id>/<uuid>`, not with the file's original name: users choose names such as `Alice Smith passport.pdf`. The key is also what the storage server writes in its own log, so the two logs can be matched.

## Testing logs

A handler keeps the stream it got at startup, so pytest's per-test capture of stderr does not see it. The `console_log` fixture in [config/tests.py](../../../../config/tests.py) swaps the handler's stream for an in-memory `io.StringIO` with `handler.setStream()` and puts the old one back after the test. The tests then check that a 500 is logged with its traceback, that 404 and 403 are not, and that a token in a URL or a request line is masked. A test of a request line calls `logging.getLogger("django.server").info(...)` with the same format string `runserver` uses, so it needs no running server.

When a test checks the text a module logs, not what the handler writes, pytest's `caplog` fixture is enough: it collects records that propagate to the root logger, before handler filters run. The upload test uses it to check that the file name is not in the log.

## Further reading

- https://docs.python.org/3/howto/logging.html
- https://docs.djangoproject.com/en/6.1/topics/logging/
