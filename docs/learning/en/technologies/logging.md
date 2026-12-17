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

Django logs through its own loggers. Two matter here:

- `django.request` logs every failed request: a 500 as `ERROR` with the traceback, and a 404 or 403 as `WARNING`.
- `django.security` logs security events: `django.security.csrf` a failed CSRF check, `django.security.DisallowedHost` a request for an unknown host name.

Without a `LOGGING` setting, Django prints these records only with `DEBUG = True`. With `DEBUG = False` it sends errors only by email to `ADMINS`, and with an empty `ADMINS` they are lost.

## The project's configuration

`LOGGING` in [config/settings.py](../../../../config/settings.py) is a dictionary for `logging.config.dictConfig()`:

- one `console` handler, a `StreamHandler` to stderr: Docker collects what a container writes to stdout and stderr, so no log files are needed;
- `django.request` at `ERROR`: only unexpected errors. 404 and 403 are `WARNING` records, so they are dropped; they are expected answers, and logging them would hide real errors in noise;
- `django.security` at `WARNING`;
- the project's applications at `WARNING`, listed once in `PROJECT_APPS`, which `INSTALLED_APPS` also uses.

`"disable_existing_loggers": False` keeps the loggers that libraries created before the setting was applied.

## No secrets in logs

Logs are read by more people and kept longer than the database, so they must not hold passwords, tokens, or personal data. Django writes the request path into its records, for example `Forbidden (CSRF cookie not set.): /accounts/verify-email/<token>/`. The email verification token is signed but not encrypted: anyone can decode the email inside it.

The filter `HideUrlSecrets` in [config/log_filters.py](../../../../config/log_filters.py) sits on the console handler. For every argument of a record that looks like a path, it asks `resolve()` which URL pattern matches and replaces the values of the `token` and `uidb64` parameters with `***`. It lives in its own module because Django configures logging before the applications are loaded, and a module that imports models could not be loaded that early.

## Testing logs

A handler keeps the stream it got at startup, so pytest's per-test capture of stderr does not see it. The `console_log` fixture in [config/tests.py](../../../../config/tests.py) swaps the handler's stream for an in-memory `io.StringIO` with `handler.setStream()` and puts the old one back after the test. The tests then check that a 500 is logged with its traceback, that 404 and 403 are not, and that a token in a URL is masked.

## Further reading

- https://docs.python.org/3/howto/logging.html
- https://docs.djangoproject.com/en/6.1/topics/logging/
