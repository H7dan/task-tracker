"""Logging filters (LOGGING in settings). Kept apart from config.errors: Django configures
logging before the applications are loaded, so this module must not import models."""

import logging

from django.urls import Resolver404, resolve

# URL parameters that carry secrets: the email verification token (which also holds the email)
# and the password reset user ID and token.
SECRET_URL_PARAMETERS = ("token", "uidb64")


class HideUrlSecrets(logging.Filter):
    """Masks secret URL parameters in the paths that Django logs with errors and CSRF failures,
    such as "Forbidden (...): /accounts/verify-email/<token>/"."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(_hide_secrets(arg) for arg in record.args)
        return True


def _hide_secrets(value):
    if not isinstance(value, str) or not value.startswith("/"):
        return value
    try:
        parameters = resolve(value).kwargs
    except Resolver404:
        return value
    for name in SECRET_URL_PARAMETERS:
        if name in parameters:
            value = value.replace(f"/{parameters[name]}/", "/***/")
    return value
