"""Logging filters (LOGGING in settings). Kept apart from config.errors: Django configures
logging before the applications are loaded, so this module must not import models."""

import logging

from django.urls import Resolver404, resolve

# URL parameters that carry secrets: the email verification token (which also holds the email)
# and the password reset user ID and token.
SECRET_URL_PARAMETERS = ("token", "uidb64")


class HideUrlSecrets(logging.Filter):
    """Masks secret URL parameters in the paths that Django logs with errors and CSRF failures,
    such as "Forbidden (...): /accounts/verify-email/<token>/", and in runserver's request
    lines, such as "GET /accounts/verify-email/<token>/ HTTP/1.1"."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(_hide_secrets(arg) for arg in record.args)
        return True


def _hide_secrets(value):
    if not isinstance(value, str):
        return value
    # Split on single spaces, so joining them back keeps the text as it was.
    return " ".join(_hide_path_secrets(word) for word in value.split(" "))


def _hide_path_secrets(word):
    if not word.startswith("/"):
        return word
    # A request line keeps the query string; resolve() needs the path alone.
    path, question_mark, query = word.partition("?")
    try:
        parameters = _url_parameters(path)
    except Exception:  # noqa: BLE001
        # A broken URL configuration fails here with the very error being logged; a filter
        # must not raise it again. Without the URL pattern, any segment may be a secret.
        return "/".join(path.split("/")[:2]) + "/***"
    secrets = {parameters[name] for name in SECRET_URL_PARAMETERS if name in parameters}
    if not secrets:
        return word
    segments = ["***" if segment in secrets else segment for segment in path.split("/")]
    return "/".join(segments) + question_mark + query


def _url_parameters(path):
    # A path without its last slash is redirected to the one with it (APPEND_SLASH),
    # and runserver logs both requests.
    for candidate in (path, path + "/"):
        try:
            return resolve(candidate).kwargs
        except Resolver404:
            continue
    return {}
